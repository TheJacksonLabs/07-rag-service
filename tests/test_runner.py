"""The eval runner, and the lesson's claims about what improves retrieval."""

import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.evals.__main__ import VARIANTS, main
from ragservice.evals.dataset import load_eval_set
from ragservice.evals.runner import Variant, run_retrieval, within_budget
from ragservice.rerank import LexicalReranker
from ragservice.search import SearchConfig
from ragservice.search_types import SearchResult

from conftest import ROOT

E = HashingEmbedder()
DEV = load_eval_set(ROOT / "eval" / "dev.jsonl")


@pytest.fixture(scope="module")
def runs(corpus_db):
    from ragservice.db import connect

    with connect(corpus_db) as conn:
        return {
            name: run_retrieval(conn, E, DEV, Variant(name, "default", config), LexicalReranker())
            for name, config in {
                "vector": SearchConfig(mode="vector"),
                "keyword": SearchConfig(mode="keyword"),
                "hybrid": SearchConfig(mode="hybrid"),
                "hybrid+rerank": SearchConfig(mode="hybrid", rerank=True),
            }.items()
        }


def test_every_answerable_question_is_scored(runs):
    run = runs["hybrid"]
    assert [s.item_id for s in run.scores] == [i.id for i in DEV if i.answerable]
    assert all(0 <= s.recall <= 1 and 0 <= s.mrr <= 1 and 0 <= s.ndcg <= 1 for s in run.scores)
    assert all(len(s.results) == 5 for s in run.scores)


def test_hybrid_beats_its_parts_and_reranking_beats_hybrid(runs):
    mrr = {name: run.mean("mrr") for name, run in runs.items()}
    assert mrr["hybrid+rerank"] > mrr["hybrid"] > max(mrr["vector"], mrr["keyword"])
    assert runs["hybrid+rerank"].mean("recall") >= runs["hybrid"].mean("recall") >= runs["keyword"].mean("recall")


def test_keyword_search_is_best_at_identifiers_worst_at_paraphrase(runs):
    by_cat = runs["keyword"].by_category("recall")
    assert by_cat["identifier"] == 1.0
    assert by_cat["paraphrase"] < 1.0


def test_failures_are_the_questions_with_missing_evidence(runs):
    run = runs["hybrid"]
    assert {s.item_id for s in run.failures()} == {s.item_id for s in run.scores if s.recall < 1}
    assert "dev-37" in {s.item_id for s in run.failures()}


def r(content: str) -> SearchResult:
    return SearchResult(0, "a.md", "T", "", content, 0.0)


def test_within_budget_keeps_the_leading_results_that_fit():
    results = [r("x" * 400), r("y" * 400), r("z" * 40)]  # 100, 100 and 10 tokens
    assert within_budget(results, 200) == results[:2]
    assert within_budget(results, 199) == results[:1]
    assert within_budget(results, 0) == []


def test_named_variants_list(capsys):
    assert main(["variants"]) == 0
    out = capsys.readouterr().out
    for name in VARIANTS:
        assert name in out
