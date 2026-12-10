"""Vector search over the ingested corpus."""

import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.search import vector_search

E = HashingEmbedder()


@pytest.fixture
def db(corpus_db):
    from ragservice.db import connect

    with connect(corpus_db) as c:
        yield c


@pytest.mark.parametrize(
    "query, source, heading",
    [
        ("how often are tier 1 databases restored in a drill", "runbooks/restore-from-backup.md", "Drills"),
        ("the ledger read replica is lagging behind", "runbooks/ledger-db-replication-lag.md", ""),
        ("what is the on-call allowance per week", "engineering/on-call.md", "Compensation"),
    ],
)
def test_vector_search_finds_the_section(db, query, source, heading):
    top = vector_search(db, E, query, k=1)[0]
    assert (top.source, top.heading) == (source, heading)


def test_results_are_ranked_by_similarity(db):
    results = vector_search(db, E, "what is the dispute fee", k=8)
    assert len(results) == 8
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(-1 <= s <= 1 for s in scores)


def test_scores_are_cosine_similarities(db):
    top = vector_search(db, E, "what is the dispute fee", k=1)[0]
    expected = float(E.embed([top.embed_text()])[0] @ E.embed(["what is the dispute fee"], kind="query")[0])
    assert top.score == pytest.approx(expected, abs=1e-5)


def test_other_collections_are_invisible(db):
    assert vector_search(db, E, "anything", collection="no-such-collection") == []
