"""Assignment 07: is it really better? Run with: pytest --assignment a07"""

import pytest

from ragservice.evals.runner import QuestionScore, RunResult, Variant
from ragservice.evals.stats import SignTest, sign_test


def run(name: str, recalls: list[float], mrrs: list[float] | None = None, ids: list[str] | None = None) -> RunResult:
    ids = ids or [f"q{i}" for i in range(len(recalls))]
    mrrs = mrrs or recalls
    scores = tuple(QuestionScore(i, "lookup", rc, m, rc, 100, rc) for i, rc, m in zip(ids, recalls, mrrs))
    return RunResult(Variant(name), 5, 600, scores)


def test_counts_wins_losses_and_ties():
    a = run("a", [1, 0, 0.5, 1, 0])
    b = run("b", [1, 1, 1.0, 0, 0])
    result = sign_test(a, b)
    assert (result.wins, result.losses, result.ties) == (2, 1, 2)  # b against a


def test_p_value_is_the_exact_two_sided_binomial():
    # 9 wins, 1 loss: P(X <= 1 | n=10, p=0.5) = 11/1024, doubled.
    a = run("a", [0] * 9 + [1])
    b = run("b", [1] * 9 + [0])
    assert sign_test(a, b).p_value == pytest.approx(2 * 11 / 1024)


def test_symmetric():
    a, b = run("a", [0, 0, 0, 1, 1]), run("b", [1, 1, 1, 0, 1])
    ab, ba = sign_test(a, b), sign_test(b, a)
    assert (ab.wins, ab.losses) == (ba.losses, ba.wins)
    assert ab.p_value == pytest.approx(ba.p_value)


def test_balanced_results_are_not_significant():
    a, b = run("a", [1, 0, 1, 0]), run("b", [0, 1, 0, 1])
    assert sign_test(a, b).p_value == pytest.approx(1.0)


def test_all_ties_means_no_evidence():
    a = run("a", [1, 0.5, 0])
    result = sign_test(a, a)
    assert result == SignTest(wins=0, losses=0, ties=3, p_value=1.0)


def test_p_value_never_exceeds_one():
    # n=1: P(X <= 0) = 0.5, doubled is 1.0, not more.
    a, b = run("a", [0, 1, 1]), run("b", [1, 1, 1])
    assert sign_test(a, b).p_value == 1.0


def test_one_question_is_never_significant_but_twenty_can_be():
    one = sign_test(run("a", [0]), run("b", [1]))
    assert one.p_value == 1.0
    twenty = sign_test(run("a", [0] * 20), run("b", [1] * 20))
    assert twenty.p_value == pytest.approx(2 * 0.5**20)
    assert twenty.significant(0.05) and not one.significant(0.05)


def test_any_metric():
    a = run("a", [1, 1, 1], mrrs=[1, 0.5, 0.5])
    b = run("b", [1, 1, 1], mrrs=[1, 1, 1])
    assert (sign_test(a, b, "recall").ties, sign_test(a, b, "mrr").wins) == (3, 2)


def test_runs_must_cover_the_same_questions():
    with pytest.raises(ValueError):
        sign_test(run("a", [1, 0], ids=["x", "y"]), run("b", [1, 0], ids=["x", "z"]))
    # Order doesn't matter, only the set of questions.
    a = run("a", [1, 0], ids=["x", "y"])
    b = run("b", [0, 1], ids=["y", "x"])
    assert sign_test(a, b).ties == 2


def test_large_n_is_computed_exactly_without_overflow():
    a = run("a", [0] * 600 + [1] * 400)
    b = run("b", [1] * 600 + [0] * 400)
    p = sign_test(a, b).p_value
    assert 0 < p < 1e-9
