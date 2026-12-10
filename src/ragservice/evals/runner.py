"""Running an eval set through search, and summarising the scores.

A *variant* is one way of searching: a collection (which fixes the chunker
and embedder) plus a SearchConfig. Running a variant scores every
answerable question; comparing variants on the same questions is how you
decide what to ship.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from statistics import mean

import psycopg

from ragservice.embeddings import Embedder
from ragservice.evals.dataset import EvalItem
from ragservice.evals.metrics import gains, score_retrieval
from ragservice.llm.tokens import estimate_tokens
from ragservice.rerank import Reranker
from ragservice.search import SearchConfig, search
from ragservice.search_types import SearchResult


@dataclass(frozen=True)
class Variant:
    name: str
    collection: str = "default"
    config: SearchConfig = SearchConfig()


@dataclass(frozen=True)
class QuestionScore:
    item_id: str
    category: str
    recall: float
    mrr: float
    ndcg: float
    context_tokens: int  # tokens of the top k results: what the prompt would cost
    budget_recall: float  # recall using only the results that fit in the token budget
    results: tuple[SearchResult, ...] = field(repr=False, default=())


@dataclass(frozen=True)
class RunResult:
    variant: Variant
    k: int
    budget: int
    scores: tuple[QuestionScore, ...]

    def mean(self, metric: str) -> float:
        return mean(getattr(s, metric) for s in self.scores)

    def by_category(self, metric: str = "recall") -> dict[str, float]:
        groups: dict[str, list[float]] = defaultdict(list)
        for s in self.scores:
            groups[s.category].append(getattr(s, metric))
        return {c: mean(v) for c, v in sorted(groups.items())}

    def failures(self) -> list[QuestionScore]:
        """Questions where not all evidence was found in the top k."""
        return [s for s in self.scores if s.recall < 1]


def within_budget(results: list[SearchResult], budget: int) -> list[SearchResult]:
    """The leading results whose content fits in `budget` tokens in total:
    what a prompt with that much room for context would actually contain."""
    kept, used = [], 0
    for r in results:
        cost = estimate_tokens(r.content)
        if used + cost > budget:
            break
        kept.append(r)
        used += cost
    return kept


def run_retrieval(
    conn: psycopg.Connection,
    embedder: Embedder,
    items: list[EvalItem],
    variant: Variant,
    reranker: Reranker | None = None,
    budget: int = 600,
) -> RunResult:
    k = variant.config.k
    scores = []
    for item in items:
        if not item.answerable:
            continue
        results = search(conn, embedder, item.question, variant.config, variant.collection, reranker)
        s = score_retrieval(results, item, k)
        fitted = within_budget(results[:k], budget)
        scores.append(
            QuestionScore(
                item_id=item.id,
                category=item.category,
                recall=s.recall,
                mrr=s.mrr,
                ndcg=s.ndcg,
                context_tokens=sum(estimate_tokens(r.content) for r in results[:k]),
                budget_recall=sum(gains(fitted, item)) / len(item.evidence),
                results=tuple(results[:k]),
            )
        )
    return RunResult(variant, k, budget, tuple(scores))
