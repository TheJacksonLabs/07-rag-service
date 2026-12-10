"""Retrieval metrics, for one question at a time.

Every metric here works from one thing: for each retrieved result, in rank
order, which evidence item (if any) it newly covers. A result that repeats
evidence an earlier result already covered earns nothing: retrieving the
same fact twice doesn't help the answer.
"""

import math
from dataclasses import dataclass

from ragservice.evals.dataset import EvalItem, normalize
from ragservice.search_types import SearchResult


def covers(result: SearchResult, item: EvalItem) -> set[int]:
    """Indices of the evidence items this result contains."""
    text = normalize(f"{result.heading} {result.content}")
    return {
        i for i, ev in enumerate(item.evidence) if result.source in ev.sources and normalize(ev.quote) in text
    }


def gains(results: list[SearchResult], item: EvalItem) -> list[int]:
    """1 at each rank whose result covers new evidence, else 0."""
    seen: set[int] = set()
    out = []
    for r in results:
        new = covers(r, item) - seen
        seen |= new
        out.append(1 if new else 0)
    return out


@dataclass(frozen=True)
class RetrievalScores:
    recall: float  # share of evidence items found in the top k
    mrr: float  # 1 / rank of the first result with evidence; 0 if none
    ndcg: float  # rank-weighted: evidence near the top counts more


def score_retrieval(results: list[SearchResult], item: EvalItem, k: int) -> RetrievalScores:
    if not item.evidence:
        raise ValueError(f"{item.id} has no evidence to score retrieval against")
    g = gains(results[:k], item)
    found = sum(g)
    first = next((rank for rank, x in enumerate(g, start=1) if x), None)
    dcg = sum(x / math.log2(rank + 1) for rank, x in enumerate(g, start=1))
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(item.evidence)) + 1))
    return RetrievalScores(
        recall=found / len(item.evidence),
        mrr=1 / first if first else 0.0,
        ndcg=dcg / ideal,
    )
