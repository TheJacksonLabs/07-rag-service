"""Assignment 04: filtered search. Run with: pytest --assignment a04"""

import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.search import vector_search

E = HashingEmbedder()
QUERY = "how do I find out why it is slow"


@pytest.fixture
def db(corpus_db):
    from ragservice.db import connect

    with connect(corpus_db) as c:
        c.autocommit = True
        yield c


def test_source_prefix_keeps_only_matching_documents(db):
    results = vector_search(db, E, QUERY, k=10, source_prefix="runbooks/")
    assert len(results) == 10
    assert all(r.source.startswith("runbooks/") for r in results)


def test_filtered_results_are_the_best_matching_ones_in_order(db):
    everything = vector_search(db, E, QUERY, k=400)
    expected = [r.chunk_id for r in everything if r.source.startswith("postmortems/")][:5]
    got = [r.chunk_id for r in vector_search(db, E, QUERY, k=5, source_prefix="postmortems/")]
    assert got == expected


def test_prefix_is_literal_not_a_pattern(db):
    assert vector_search(db, E, QUERY, k=5, source_prefix="%") == []
    assert vector_search(db, E, QUERY, k=5, source_prefix="run_ooks/") == []
    assert len(vector_search(db, E, QUERY, k=5, source_prefix="faq/glossary.md")) == 1


def test_tags_must_all_be_present(db):
    results = vector_search(db, E, QUERY, k=8, tags=["runbook", "databases"])
    assert {r.source for r in results} <= {
        "runbooks/ledger-db-replication-lag.md",
        "runbooks/ledger-db-disk-full.md",
        "runbooks/restore-from-backup.md",
    }
    assert len(results) == 8
    assert vector_search(db, E, QUERY, k=5, tags=["runbook", "no-such-tag"]) == []


def test_filters_combine(db):
    results = vector_search(db, E, QUERY, k=20, source_prefix="runbooks/", tags=["ledger"])
    assert results and all(r.source.startswith("runbooks/ledger-") or r.source == "runbooks/batch-settlement-failed.md" for r in results)


def test_no_filters_is_unchanged(db):
    assert vector_search(db, E, QUERY, k=5, source_prefix=None, tags=None) == vector_search(db, E, QUERY, k=5)
    assert vector_search(db, E, QUERY, k=5, tags=[]) == vector_search(db, E, QUERY, k=5)


def test_api_accepts_filters(client):
    resp = client.post("/search", json={"query": QUERY, "k": 4, "mode": "vector", "source_prefix": "product/", "tags": ["api"]})
    assert resp.status_code == 200, resp.text
    results = resp.json()["results"]
    assert len(results) == 4 and all(r["source"].startswith("product/") for r in results)


def test_api_validates_filters(client):
    for body in [
        {"query": QUERY, "source_prefix": ""},
        {"query": QUERY, "source_prefix": "x" * 201},
        {"query": QUERY, "tags": "runbook"},
        {"query": QUERY, "tags": [""]},
        {"query": QUERY, "tags": [f"t{i}" for i in range(11)]},
    ]:
        assert client.post("/search", json=body).status_code == 422, body
