"""The eval set is valid, and the metrics compute what they claim."""

import math

import pytest

from ragservice.corpus import Document, load_corpus
from ragservice.evals.dataset import EvalItem, Evidence, load_eval_set, normalize, validate
from ragservice.evals.metrics import covers, gains, score_retrieval
from ragservice.search_types import SearchResult

from conftest import ROOT


def item(*quotes: str, sources=("a.md",)) -> EvalItem:
    return EvalItem(
        id="t-1",
        category="lookup",
        question="What?",
        evidence=tuple(Evidence(tuple(sources), q) for q in quotes),
        answer=("x",),
        answerable=True,
    )


def res(content: str, source: str = "a.md", heading: str = "") -> SearchResult:
    return SearchResult(0, source, "T", heading, content, 0.0)


def test_the_dev_set_is_valid():
    items = load_eval_set(ROOT / "eval" / "dev.jsonl")
    assert validate(items, load_corpus()) == []
    assert len(items) >= 40
    assert sum(not i.answerable for i in items) >= 4
    assert len({i.category for i in items}) >= 6


def test_normalize_ignores_formatting():
    assert normalize("Up to **EUR 60**\n  per `day` | ok") == "up to eur 60 per day ok"


def test_validate_catches_bad_labels():
    docs = [Document("a.md", "A", "Meals are up to **EUR 60 per day**.\n")]
    good = EvalItem("x-1", "lookup", "What is the meal limit?", (Evidence(("a.md",), "eur 60 per day"),), ("EUR 60",), True)
    assert validate([good], docs) == []
    bad = [
        EvalItem("x-1", "lookup", "Meal limit?", (Evidence(("a.md",), "eur 75 per day"),), ("EUR 60",), True),
        EvalItem("x-1", "lookup", "Meal limit?", (Evidence(("b.md",), "eur 60"),), ("EUR 60",), True),
        EvalItem("x-2", "unanswerable", "Is EUR 60 per day the limit?", (Evidence(("a.md",), "eur 60 per day"),), (), False),
        EvalItem("x-3", "vibes", "Meal limit", (), (), True),
        EvalItem("x-4", "lookup", "Meal limit?", (Evidence(("a.md",), "eur 60"),), ("EUR 99",), True),
    ]
    errors = "\n".join(validate(bad, docs))
    for expected in [
        "quote 'eur 75 per day' not found in a.md",
        "duplicate id",
        "unknown source b.md",
        "contains its own evidence quote",
        "unknown category 'vibes'",
        "should end with '?'",
        "need evidence",
        "answer fact 'EUR 99' is not in any evidence document",
    ]:
        assert expected in errors, expected


def test_covers_needs_the_right_source_and_the_quote():
    it = item("eur 60 per day", sources=("a.md", "b.md"))
    assert covers(res("Meals: up to **EUR 60 per\nday**."), it) == {0}
    assert covers(res("Meals: up to EUR 60 per day.", source="b.md"), it) == {0}
    assert covers(res("Meals: up to EUR 60 per day.", source="c.md"), it) == set()
    assert covers(res("Meals: up to EUR 75 per day."), it) == set()


def test_repeated_evidence_earns_nothing():
    it = item("alpha", "beta")
    assert gains([res("alpha"), res("alpha again"), res("x"), res("beta")], it) == [1, 0, 0, 1]


def test_retrieval_scores():
    it = item("alpha", "beta")
    s = score_retrieval([res("x"), res("alpha"), res("y"), res("beta")], it, k=4)
    assert s.recall == 1.0
    assert s.mrr == 0.5
    ideal = 1 + 1 / math.log2(3)
    assert s.ndcg == pytest.approx((1 / math.log2(3) + 1 / math.log2(5)) / ideal)


def test_k_cuts_the_list():
    it = item("alpha", "beta")
    s = score_retrieval([res("alpha"), res("x"), res("beta")], it, k=2)
    assert (s.recall, s.mrr) == (0.5, 1.0)
    assert s.ndcg == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_nothing_found_scores_zero():
    s = score_retrieval([res("x")], item("alpha"), k=5)
    assert (s.recall, s.mrr, s.ndcg) == (0.0, 0.0, 0.0)


def test_unanswerable_questions_have_no_retrieval_score():
    with pytest.raises(ValueError):
        score_retrieval([], EvalItem("u", "unanswerable", "Q?", (), (), False), k=5)
