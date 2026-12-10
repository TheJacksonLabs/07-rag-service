"""Assignment 05: linear fusion. Run with: pytest --assignment a05"""

import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.fusion import fuse_linear
from ragservice.search import SearchConfig, keyword_search, search, vector_search
from ragservice.search_types import SearchResult


def r(chunk_id: int, score: float) -> SearchResult:
    return SearchResult(chunk_id, f"doc{chunk_id}.md", "T", "", f"content {chunk_id}", score)


def scores(results):
    return {x.chunk_id: round(x.score, 6) for x in results}


def test_scores_are_min_max_normalised_then_weighted():
    vector = [r(1, 0.9), r(2, 0.7), r(3, 0.5)]  # normalised: 1, 0.5, 0
    keyword = [r(3, 0.2), r(4, 0.1)]  # normalised: 1, 0
    fused = fuse_linear([vector, keyword], [0.7, 0.3])
    assert scores(fused) == {1: 0.7, 2: 0.35, 3: 0.3, 4: 0.0}
    assert [x.chunk_id for x in fused] == [1, 2, 3, 4]


def test_missing_from_a_list_counts_as_zero_there():
    fused = fuse_linear([[r(1, 5.0), r(2, 1.0)], [r(2, 3.0), r(3, 1.0)]], [0.5, 0.5])
    assert scores(fused) == {1: 0.5, 2: 0.5, 3: 0.0}


def test_ties_break_by_chunk_id():
    fused = fuse_linear([[r(7, 1.0), r(5, 0.0)], [r(5, 1.0), r(7, 0.0)]], [0.5, 0.5])
    assert [x.chunk_id for x in fused] == [5, 7]


def test_a_list_whose_scores_are_all_equal_normalises_to_one():
    fused = fuse_linear([[r(1, 0.3), r(2, 0.3)]], [1.0])
    assert scores(fused) == {1: 1.0, 2: 1.0}


def test_results_keep_their_fields():
    (x,) = fuse_linear([[r(1, 0.4)]], [1.0])
    assert (x.chunk_id, x.source, x.content) == (1, "doc1.md", "content 1") and x.score == 1.0


def test_bad_weights():
    with pytest.raises(ValueError):
        fuse_linear([[r(1, 1)], [r(2, 1)]], [1.0])
    with pytest.raises(ValueError):
        fuse_linear([[r(1, 1)]], [-0.5])
    assert fuse_linear([[], []], [0.5, 0.5]) == []


@pytest.fixture
def db(corpus_db):
    from ragservice.db import connect

    with connect(corpus_db) as c:
        c.autocommit = True
        yield c


def test_search_with_linear_fusion(db):
    e = HashingEmbedder()
    q = "what is the meal limit when travelling"
    config = SearchConfig(mode="hybrid", k=5, fusion="linear", vector_weight=0.5)
    expected = fuse_linear([vector_search(db, e, q, 30), keyword_search(db, q, 30)], [0.5, 0.5])[:5]
    assert search(db, e, q, config) == expected
    # vector_weight=1 is pure vector order; 0 is pure keyword order.
    only_vector = search(db, e, q, SearchConfig(mode="hybrid", k=5, fusion="linear", vector_weight=1.0))
    assert [x.chunk_id for x in only_vector] == [x.chunk_id for x in vector_search(db, e, q, 5)]
    only_keyword = search(db, e, q, SearchConfig(mode="hybrid", k=5, fusion="linear", vector_weight=0.0))
    assert [x.chunk_id for x in only_keyword] == [x.chunk_id for x in keyword_search(db, q, 5)]


def test_rrf_stays_the_default(db):
    assert SearchConfig().fusion == "rrf"


def test_api(client):
    body = {"query": "what is the meal limit when travelling", "fusion": "linear", "vector_weight": 0.8}
    resp = client.post("/search", json=body)
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["results"]) == 5
    # The API really uses them: all the weight on vectors gives vector search's order.
    q = "what is the meal limit when travelling"
    linear = client.post("/search", json={"query": q, "fusion": "linear", "vector_weight": 1.0}).json()
    vector = client.post("/search", json={"query": q, "mode": "vector"}).json()
    assert [x["chunk_id"] for x in linear["results"]] == [x["chunk_id"] for x in vector["results"]]
    for bad in [{"fusion": "average"}, {"vector_weight": 1.5}, {"vector_weight": -0.1}]:
        assert client.post("/search", json={"query": "x", **bad}).status_code == 422, bad
