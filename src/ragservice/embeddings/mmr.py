"""Maximal marginal relevance: relevant results that aren't all the same.

Plain top-k by similarity happily returns five near-identical chunks (the
same paragraph from overlapping chunks, or the 2025 and 2026 version of a
policy). MMR picks greedily: each next result is the one with the best
balance of relevance to the query and difference from what's already picked.
"""

import numpy as np


def mmr(query: np.ndarray, candidates: np.ndarray, k: int, lambda_: float = 0.5) -> list[int]:
    if not 0.0 <= lambda_ <= 1.0:
        raise ValueError("lambda_ must be between 0 and 1")
    n = len(candidates)
    if k <= 0 or n == 0:
        return []
    relevance = candidates @ query
    pairwise = candidates @ candidates.T
    picked: list[int] = []
    remaining = list(range(n))
    while remaining and len(picked) < k:
        best, best_score = remaining[0], -np.inf
        for i in remaining:  # in index order, so ties go to the lower index
            redundancy = max((pairwise[i, j] for j in picked), default=0.0)
            score = lambda_ * relevance[i] - (1 - lambda_) * redundancy
            if score > best_score:
                best, best_score = i, score
        picked.append(best)
        remaining.remove(best)
    return picked
