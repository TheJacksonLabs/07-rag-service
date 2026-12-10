"""Scoring answers, not just retrieval.

For each question, four things can be checked automatically against the
labels:

- **correct**: the share of the expected answer facts the answer contains
  (0 if it refused). For unanswerable questions there's nothing to get
  right except refusing.
- **refusal_ok**: did it refuse exactly when it should? Answering an
  unanswerable question is the worst failure a RAG system has: a confident,
  made-up answer.
- **grounded**: the share of the answer's facts that appear in the sources
  it *cited*. An answer can be correct by luck (or from the model's own
  knowledge) while citing the wrong passage; grounded catches that.
- **citation_precision**: the share of citations that point at a chunk
  containing labelled evidence.

These are deliberately simple string checks. They're blunt (a correct
answer worded "sixty euros" fails "EUR 60"), but they're deterministic,
free and good at catching regressions. Teams usually add an LLM-as-judge
for nuance, and check the judge against human labels first.
"""

from dataclasses import dataclass
from statistics import mean

import psycopg

from ragservice.answer import Answer, answer_question
from ragservice.embeddings import Embedder
from ragservice.evals.dataset import EvalItem, normalize
from ragservice.evals.metrics import covers
from ragservice.evals.runner import Variant
from ragservice.llm import LLMProvider
from ragservice.rerank import Reranker


@dataclass(frozen=True)
class AnswerScore:
    item_id: str
    category: str
    answerable: bool
    refused: bool
    correct: float
    refusal_ok: bool
    grounded: float | None  # None when there's nothing to check (refused)
    citation_precision: float | None  # None when nothing was cited
    cost_usd: float
    input_tokens: int
    answer: str


def score_answer(item: EvalItem, answer: Answer) -> AnswerScore:
    text = normalize(answer.text)
    facts = [normalize(f) for f in item.answer]
    if item.answerable and not answer.refused:
        correct = sum(f in text for f in facts) / len(facts)
    else:
        correct = 0.0
    by_id = {s.chunk_id: s for s in answer.sources}
    cited = [by_id[c.chunk_id] for c in answer.citations]
    grounded = None
    if not answer.refused and facts:
        cited_text = normalize(" ".join(f"{s.heading} {s.content}" for s in cited))
        present = [f for f in facts if f in text]
        grounded = (sum(f in cited_text for f in present) / len(present)) if present else 0.0
    precision = None
    if cited and item.answerable:
        precision = sum(bool(covers(s, item)) for s in cited) / len(cited)
    return AnswerScore(
        item_id=item.id,
        category=item.category,
        answerable=item.answerable,
        refused=answer.refused,
        correct=correct,
        refusal_ok=answer.refused != item.answerable,
        grounded=grounded,
        citation_precision=precision,
        cost_usd=answer.cost_usd,
        input_tokens=answer.usage.input_tokens,
        answer=answer.text,
    )


@dataclass(frozen=True)
class AnswerRun:
    variant: Variant
    max_context_tokens: int
    scores: tuple[AnswerScore, ...]

    def summary(self) -> dict[str, float]:
        answerable = [s for s in self.scores if s.answerable]
        grounded = [s.grounded for s in self.scores if s.grounded is not None]
        precision = [s.citation_precision for s in self.scores if s.citation_precision is not None]
        return {
            "correct": mean(s.correct for s in answerable),
            "refusal_accuracy": mean(s.refusal_ok for s in self.scores),
            "false_refusals": sum(s.refused for s in answerable),
            "false_answers": sum(not s.refused for s in self.scores if not s.answerable),
            "grounded": mean(grounded) if grounded else 0.0,
            "citation_precision": mean(precision) if precision else 0.0,
            "mean_input_tokens": mean(s.input_tokens for s in self.scores),
            "total_cost_usd": sum(s.cost_usd for s in self.scores),
        }


def run_answers(
    conn: psycopg.Connection,
    embedder: Embedder,
    llm: LLMProvider,
    items: list[EvalItem],
    variant: Variant,
    reranker: Reranker | None = None,
    max_context_tokens: int = 1500,
) -> AnswerRun:
    scores = []
    for item in items:
        answer = answer_question(
            conn, embedder, llm, item.question, variant.config, variant.collection, reranker, max_context_tokens
        )
        scores.append(score_answer(item, answer))
    return AnswerRun(variant, max_context_tokens, tuple(scores))
