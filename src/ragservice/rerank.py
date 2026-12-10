"""Reranking: a second, more careful look at the top candidates.

Retrieval has to be fast over the whole collection, so it uses cheap
signals: one vector per chunk, or word overlap from an index. A reranker
only looks at the few dozen candidates retrieval returned, so it can afford
to be slower and smarter, and reorders them.

In production the usual reranker is a *cross-encoder*: a model that reads
the query and one chunk together and outputs a relevance score (Voyage,
Cohere and others sell them; open ones run on a GPU). Reading both texts
together is what makes it better than comparing two separately computed
vectors. Two rerankers here:

- LexicalReranker: BM25 over the candidates, offline and deterministic.
- LLMReranker: asks the LLM to order the candidates. Real only with a real
  model; with the fake it's a no-op.
"""

import math
import re
from collections import Counter
from dataclasses import replace
from typing import Protocol

from ragservice.llm import LLMProvider, Message
from ragservice.search_types import SearchResult
from ragservice.text import terms


class Reranker(Protocol):
    name: str

    def rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]:
        """The same results, reordered best first, with new scores."""
        ...


class LexicalReranker:
    """BM25, the classic ranking function of search engines, computed over
    the candidate set.

    BM25 improves on "count the shared words" in two ways that matter:

    - **IDF:** a word that appears in few candidates ("chargeback") counts
      for much more than one in all of them ("policy").
    - **Saturation and length:** the 5th occurrence of a word adds less than
      the 1st (k1), and long chunks don't win just by being long (b).

    Postgres's ts_rank has neither IDF nor saturation, which is why this
    second pass helps. Terms from the title and heading are counted twice
    (a poor man's BM25F): a chunk *about* the topic beats one that mentions
    it.

    The final score blends BM25 with the candidate's retrieval rank: the
    retrievers know things BM25 doesn't (vectors see synonyms), and
    throwing that away entirely makes reranking worse, not better.
    """

    name = "lexical"

    def __init__(self, k1: float = 1.2, b: float = 0.75, prior_weight: float = 0.5):
        self.k1, self.b, self.prior_weight = k1, b, prior_weight

    def rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]:
        if not results:
            return []
        q = set(terms(query))
        docs = [Counter(terms(f"{r.title} {r.heading}") * 2 + terms(r.content)) for r in results]
        n = len(docs)
        avgdl = sum(sum(d.values()) for d in docs) / n or 1.0
        df = Counter(t for d in docs for t in q if t in d)
        bm25 = []
        for d in docs:
            dl = sum(d.values())
            score = 0.0
            for t in q:
                tf = d.get(t, 0)
                if tf:
                    idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                    score += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * dl / avgdl))
            bm25.append(score)
        top = max(bm25) or 1.0
        scored = []
        for rank, (r, s) in enumerate(zip(results, bm25)):
            prior = 1.0 - rank / n  # 1 for the first candidate, falling to ~0
            scored.append((s / top + self.prior_weight * prior, rank, r))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [replace(r, score=s) for s, _, r in scored]


RERANK_PROMPT = """Rank these passages by how well they answer the question. \
Reply with only the passage numbers, most relevant first, separated by commas. \
Leave out passages that are irrelevant.

<question>
{question}
</question>

{passages}"""


class LLMReranker:
    """Asks the LLM to order the candidates.

    Strong, slow and paid: one extra LLM call per search, with every
    candidate in the prompt. Parsing is defensive: numbers that aren't
    candidates are ignored, and candidates the model leaves out keep their
    original order after the ones it ranked. A production version would use
    structured outputs to get guaranteed JSON back.
    """

    name = "llm"

    def __init__(self, llm: LLMProvider, max_candidates: int = 20):
        self.llm, self.max_candidates = llm, max_candidates

    def rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]:
        candidates = results[: self.max_candidates]
        passages = "\n\n".join(
            f'<passage id="{i}">\n{r.embed_text()}\n</passage>' for i, r in enumerate(candidates, start=1)
        )
        reply = self.llm.complete(
            "You rank search results.",
            [Message("user", RERANK_PROMPT.format(question=query, passages=passages))],
            # The reply is a short list of numbers, but on current Claude
            # models max_tokens also covers thinking: too tight a cap leaves
            # an empty reply, and the ranking silently falls back to the
            # original order.
            max_tokens=1024,
        )
        order: list[int] = []
        for m in re.findall(r"\d+", reply.text):
            i = int(m) - 1
            if 0 <= i < len(candidates) and i not in order:
                order.append(i)
        order += [i for i in range(len(candidates)) if i not in order]
        n = len(order)
        reranked = [replace(candidates[i], score=(n - pos) / n) for pos, i in enumerate(order)]
        return reranked + results[self.max_candidates :]


def make_reranker(name: str, llm: LLMProvider | None = None) -> Reranker:
    if name == "lexical":
        return LexicalReranker()
    if name == "llm":
        if llm is None:
            raise ValueError("the llm reranker needs an LLM")
        return LLMReranker(llm)
    raise ValueError(f"unknown reranker {name!r} (want lexical or llm)")
