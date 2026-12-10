"""Assignment 02: diverse results with MMR. Run with: pytest --assignment a02"""

import numpy as np
import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.embeddings.mmr import mmr


def unit(*xs: float) -> np.ndarray:
    v = np.array(xs, dtype=np.float32)
    return v / np.linalg.norm(v)


QUERY = unit(1, 0, 0)
# 0 and 1 are near-duplicates, both very relevant; 2 is a bit less relevant
# but different; 3 is irrelevant.
CANDIDATES = np.stack([unit(0.9, 0.436, 0), unit(0.88, 0.47, 0.05), unit(0.8, -0.6, 0), unit(0, 0, 1)])


def test_lambda_one_is_plain_relevance_order():
    assert mmr(QUERY, CANDIDATES, k=4, lambda_=1.0) == [0, 1, 2, 3]


def test_balanced_mmr_skips_the_near_duplicate():
    assert mmr(QUERY, CANDIDATES, k=2, lambda_=0.5) == [0, 2]


def test_first_pick_is_always_the_most_relevant():
    for lam in (0.0, 0.3, 0.7, 1.0):
        assert mmr(QUERY, CANDIDATES, k=1, lambda_=lam) == [0]


def test_lambda_zero_maximises_difference_after_the_first():
    # After 0, the candidate least similar to anything picked is 3.
    assert mmr(QUERY, CANDIDATES, k=2, lambda_=0.0) == [0, 3]


def test_exact_formula():
    # Pick 0 first. Then for each remaining i:
    #   0.7 * sim(q, i) - 0.3 * max(sim(i, picked))
    q = unit(1, 0)
    c = np.stack([unit(1, 0.1), unit(1, 0.2), unit(0.5, -1)])
    sims = c @ q
    second = [0.7 * sims[i] - 0.3 * float(c[i] @ c[0]) for i in (1, 2)]
    expected = 1 if second[0] > second[1] else 2
    assert mmr(q, c, k=2, lambda_=0.7) == [0, expected]


def test_redundancy_is_the_max_over_everything_picked():
    # By the third pick, two results are picked. Redundancy is the highest
    # similarity to any of them: not the sum, not the mean (with those,
    # this would pick 2 instead of 0).
    q = unit(1, 0, 0)
    c = np.stack([unit(-0.7, 0.6, 0.4), unit(0.6, -0.6, 0.6), unit(-0.5, -0.7, 0.6), unit(0.7, 0.7, -0.1)])
    assert mmr(q, c, k=3, lambda_=0.5) == [3, 1, 0]


def test_k_larger_than_candidates_returns_all_once():
    picked = mmr(QUERY, CANDIDATES, k=10, lambda_=0.5)
    assert sorted(picked) == [0, 1, 2, 3]


def test_ties_go_to_the_lower_index():
    c = np.stack([unit(1, 1), unit(1, 1), unit(1, 1)])
    assert mmr(unit(1, 1), c, k=3, lambda_=0.5) == [0, 1, 2]


def test_edge_cases():
    assert mmr(QUERY, CANDIDATES, k=0) == []
    assert mmr(QUERY, np.zeros((0, 3), dtype=np.float32), k=3) == []
    with pytest.raises(ValueError):
        mmr(QUERY, CANDIDATES, k=2, lambda_=1.5)


def test_default_lambda_is_half():
    assert mmr(QUERY, CANDIDATES, k=2) == mmr(QUERY, CANDIDATES, k=2, lambda_=0.5)


def test_on_real_text():
    e = HashingEmbedder()
    texts = [
        "Refunds reach the customer's card in 5 to 10 working days.",
        "Refunds reach the card of the customer in 5-10 working days.",
        "There is no fee for refunds, but the fee for the payment is kept.",
    ]
    q = e.embed(["how long until refunds reach the card"], kind="query")[0]
    vectors = e.embed(texts)
    assert set(mmr(q, vectors, k=2, lambda_=1.0)) == {0, 1}  # by relevance alone: the duplicate pair
    assert 2 in mmr(q, vectors, k=2, lambda_=0.3)  # with diversity, the different fact gets in
