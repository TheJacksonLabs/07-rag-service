"""Combining ranked lists from different retrievers.

Vector search and keyword search produce scores on incomparable scales: a
cosine similarity of 0.42 and a ts_rank of 0.09 can't be added. Reciprocal
rank fusion (RRF) sidesteps the problem by ignoring scores entirely and
using only ranks:

    score(chunk) = sum over lists of 1 / (k + rank in that list)

A chunk ranked 1st in one list and 3rd in the other beats one ranked 1st in
only one list. k (60 in the original paper) damps the advantage of the very
top ranks, so agreement between lists matters more than one list's #1.
"""

from dataclasses import replace

from ragservice.search_types import SearchResult


def rrf(result_lists: list[list[SearchResult]], k: int = 60) -> list[SearchResult]:
    scores: dict[int, float] = {}
    first_seen: dict[int, SearchResult] = {}
    for results in result_lists:
        for rank, r in enumerate(results, start=1):
            scores[r.chunk_id] = scores.get(r.chunk_id, 0.0) + 1.0 / (k + rank)
            first_seen.setdefault(r.chunk_id, r)
    # Ties broken by chunk id, so the order never depends on dict order.
    ordered = sorted(scores, key=lambda cid: (-scores[cid], cid))
    return [replace(first_seen[cid], score=scores[cid]) for cid in ordered]


def fuse_linear(result_lists: list[list[SearchResult]], weights: list[float]) -> list[SearchResult]:
    """Weighted sum of min-max normalised scores (assignment 05).

    Each list's scores are rescaled to 0..1 (best = 1, worst = 0; all-equal
    lists become all 1), a chunk missing from a list scores 0 there, and the
    fused score is the weighted sum. Unlike RRF this uses the size of the
    score gaps, which helps when one retriever is confident and hurts when
    its scores are poorly calibrated.
    """
    if len(weights) != len(result_lists):
        raise ValueError("one weight per result list")
    if any(w < 0 for w in weights):
        raise ValueError("weights must not be negative")
    scores: dict[int, float] = {}
    first_seen: dict[int, SearchResult] = {}
    for results, weight in zip(result_lists, weights):
        if not results:
            continue
        hi, lo = max(x.score for x in results), min(x.score for x in results)
        for x in results:
            norm = 1.0 if hi == lo else (x.score - lo) / (hi - lo)
            scores[x.chunk_id] = scores.get(x.chunk_id, 0.0) + weight * norm
            first_seen.setdefault(x.chunk_id, x)
    ordered = sorted(scores, key=lambda cid: (-scores[cid], cid))
    return [replace(first_seen[cid], score=scores[cid]) for cid in ordered]
