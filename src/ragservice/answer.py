"""Answering a question: retrieve, build the prompt, ask the LLM, check the
citations.

    question ──► search ──► fit the best chunks into a token budget ──► prompt ──► LLM
                                                                                   │
              Answer(text, citations, refused, usage, cost) ◄── parse [n] citations ◄┘
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

import psycopg

from ragservice.embeddings import Embedder
from ragservice.llm import LLMProvider, Message, Usage
from ragservice.llm.pricing import cost_usd
from ragservice.llm.tokens import estimate_tokens
from ragservice.prompt import REFUSAL, SYSTEM_PROMPT, render_source, render_user_message
from ragservice.rerank import Reranker
from ragservice.search import SearchConfig, search
from ragservice.search_types import SearchResult


@dataclass(frozen=True)
class Citation:
    n: int  # the number the answer used: [n]
    chunk_id: int
    source: str
    title: str
    heading: str


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    refused: bool
    citations: tuple[Citation, ...]
    # Numbers in [n] that didn't match any source: a model making up a
    # citation is a red flag worth counting.
    invalid_citations: tuple[int, ...]
    sources: tuple[SearchResult, ...]  # what was in the prompt, in order
    model: str
    usage: Usage
    cost_usd: float
    stop_reason: str


@dataclass(frozen=True)
class Prompt:
    system: str
    messages: list[Message]
    sources: list[SearchResult]


def build_prompt(question: str, results: list[SearchResult], max_context_tokens: int) -> Prompt:
    """Fit the best results into the context budget, in rank order.

    Results are taken best first. One that doesn't fit is skipped (a
    smaller, lower-ranked one may still fit), and exact duplicates are
    dropped: they cost tokens and add nothing. The sources are numbered in
    the order they appear, which is the order of relevance; models tend to
    pay most attention to the beginning and end of long contexts, so the
    best passage goes first.
    """
    chosen: list[SearchResult] = []
    rendered: list[str] = []
    used = 0
    seen: set[str] = set()
    for r in results:
        if r.content in seen:
            continue
        block = render_source(len(chosen) + 1, r.title, r.source, _with_heading(r))
        cost = estimate_tokens(block)
        if used + cost > max_context_tokens:
            continue
        chosen.append(r)
        rendered.append(block)
        seen.add(r.content)
        used += cost
    return Prompt(SYSTEM_PROMPT, [Message("user", render_user_message(question, rendered))], chosen)


def _with_heading(r: SearchResult) -> str:
    # The heading goes back in as a Markdown heading: "16 weeks at full pay"
    # means little without "## Non-birthing parents" above it.
    return f"## {r.heading}\n\n{r.content}" if r.heading else r.content


CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def parse_citations(text: str, sources: list[SearchResult]) -> tuple[tuple[Citation, ...], tuple[int, ...]]:
    """The sources an answer cites with [n] (or [1, 2]), in order of first
    use, and any numbers that match no source."""
    valid: list[Citation] = []
    invalid: list[int] = []
    for group in CITATION.findall(text):
        for n in (int(x) for x in group.split(",")):
            if 1 <= n <= len(sources):
                if n not in [c.n for c in valid]:
                    r = sources[n - 1]
                    valid.append(Citation(n, r.chunk_id, r.source, r.title, r.heading))
            elif n not in invalid:
                invalid.append(n)
    return tuple(valid), tuple(invalid)


def is_refusal(text: str) -> bool:
    return text.strip().startswith(REFUSAL[:-1])  # tolerate a missing full stop


class CostCapTooLow(Exception):
    pass


def _worst_case(llm: LLMProvider, prompt: Prompt, max_tokens: int) -> float:
    return cost_usd(llm.model, Usage(llm.count_tokens(prompt.system, prompt.messages), max_tokens))


def answer_question(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMProvider,
    question: str,
    config: SearchConfig = SearchConfig(mode="hybrid", rerank=True),
    collection: str = "default",
    reranker: Reranker | None = None,
    max_context_tokens: int = 1500,
    max_tokens: int = 1024,
    before_llm: Callable[[Prompt, int], None] | None = None,
    max_cost_usd: float | None = None,
) -> Answer:
    """`before_llm(prompt, max_tokens)` runs just before the LLM call, when
    the cost of the call can be estimated: the place for a budget check
    (lesson 09). It may raise to stop the call."""
    results = search(conn, embedder, question, config, collection, reranker)
    prompt = build_prompt(question, results, max_context_tokens)
    if max_cost_usd is not None and prompt.sources:
        # Boss: drop the lowest-ranked sources until the worst case (all
        # input plus max_tokens of output) fits the cap.
        sources = list(prompt.sources)
        while sources and _worst_case(llm, prompt, max_tokens) > max_cost_usd:
            sources.pop()
            prompt = build_prompt(question, sources, max_context_tokens)
        if not sources:
            raise CostCapTooLow(
                f"no answer fits ${max_cost_usd:.4f}: the answer alone may cost "
                f"${cost_usd(llm.model, Usage(0, max_tokens)):.4f}"
            )
    if not prompt.sources:
        # Nothing to answer from: refuse without paying for an LLM call.
        return Answer(question, REFUSAL, True, (), (), (), llm.model, Usage(0, 0), 0.0, "end_turn")
    if before_llm is not None:
        before_llm(prompt, max_tokens)
    completion = llm.complete(prompt.system, prompt.messages, max_tokens)
    refused = completion.stop_reason == "refusal" or is_refusal(completion.text)
    citations, invalid = ((), ()) if refused else parse_citations(completion.text, prompt.sources)
    return Answer(
        question=question,
        text=completion.text if completion.text else REFUSAL,
        refused=refused,
        citations=citations,
        invalid_citations=invalid,
        sources=tuple(prompt.sources),
        model=completion.model,
        usage=completion.usage,
        cost_usd=cost_usd(completion.model, completion.usage),
        stop_reason=completion.stop_reason,
    )
