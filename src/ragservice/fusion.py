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
