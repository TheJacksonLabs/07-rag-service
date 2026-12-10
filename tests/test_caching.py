"""Embedding cache, answer caches, the cost ledger and the budget."""

import numpy as np
import pytest

from ragservice.caching import CachedEmbedder, answer_key, normalize_question
from ragservice.embeddings import HashingEmbedder

Q = "How long are idempotency keys remembered?"


# --- the embedding cache ----------------------------------------------------------


@pytest.fixture
def pool(database_url):
    from conftest import clear_caches_and_ledger
    from ragservice.db import create_pool

    clear_caches_and_ledger(database_url)
    p = create_pool(database_url)
    yield p
    p.close()


def test_cached_embeddings_are_identical_and_computed_once(pool):
    inner = HashingEmbedder()
    cached = CachedEmbedder(inner, pool)
    texts = ["alpha beta", "gamma delta", "alpha beta"]
    first = cached.embed(texts)
    assert np.allclose(first, inner.embed(texts))
    assert (cached.hits, cached.misses) == (1, 2)  # two distinct texts computed, the repeat reused
    second = cached.embed(texts)
    assert np.allclose(second, first)
    assert (cached.hits, cached.misses) == (4, 2)
    assert cached.name == inner.name and cached.dim == inner.dim


def test_queries_and_documents_are_cached_separately(pool):
    cached = CachedEmbedder(HashingEmbedder(), pool)
    cached.embed(["same text"], kind="document")
    cached.embed(["same text"], kind="query")
    assert cached.misses == 2


def test_empty_batch(pool):
    assert CachedEmbedder(HashingEmbedder(), pool).embed([]).shape == (0, 512)


# --- keys ---------------------------------------------------------------------------


def test_trivially_different_questions_share_a_key():
    assert normalize_question("  How long are idempotency keys REMEMBERED?? ") == "how long are idempotency keys remembered"
    s = {"k": 5}
    assert answer_key("default", 3, Q, s) == answer_key("default", 3, "how long are  idempotency keys remembered", s)


def test_everything_that_changes_the_answer_changes_the_key():
    base = answer_key("default", 3, Q, {"k": 5, "model": "a"})
    assert base != answer_key("other", 3, Q, {"k": 5, "model": "a"})
    assert base != answer_key("default", 4, Q, {"k": 5, "model": "a"})
    assert base != answer_key("default", 3, Q, {"k": 6, "model": "a"})
    assert base != answer_key("default", 3, Q, {"k": 5, "model": "b"})
    assert base != answer_key("default", 3, "How long are refunds remembered?", {"k": 5, "model": "a"})


# --- the exact answer cache through the API -----------------------------------------------


def test_the_second_identical_question_is_free(client):
    first = client.post("/answer", json={"question": Q}).json()
    assert first["cached"] is None and first["cost_usd"] > 0
    again = client.post("/answer", json={"question": "how long are idempotency keys remembered"}).json()
    assert again["cached"] == "exact" and again["cost_usd"] == 0.0
    assert again["answer"] == first["answer"] and again["citations"] == first["citations"]
    usage = client.get("/usage").json()
    assert usage["answers"] == 2 and usage["exact_cache_hits"] == 1 and usage["llm_calls"] == 1


def test_cache_false_always_asks_the_llm(client):
    client.post("/answer", json={"question": Q})
    assert client.post("/answer", json={"question": Q, "cache": False}).json()["cached"] is None
    assert client.get("/usage").json()["llm_calls"] == 2


def test_different_settings_are_different_entries(client):
    client.post("/answer", json={"question": Q})
    assert client.post("/answer", json={"question": Q, "max_context_tokens": 800}).json()["cached"] is None
    assert client.post("/answer", json={"question": Q, "rerank": False}).json()["cached"] is None


def test_changing_the_collection_invalidates_its_answers(client, collection):
    doc = {"collection": collection, "source": "notes/kettle.md", "title": "Kettle", "text": "## Descaling\n\nThe kettle is descaled every Friday."}
    client.post("/documents", json=doc)
    q = {"question": "When is the kettle descaled?", "collection": collection}
    assert "Friday" in client.post("/answer", json=q).json()["answer"]
    assert client.post("/answer", json=q).json()["cached"] == "exact"
    client.post("/documents", json={**doc, "text": "## Descaling\n\nThe kettle is descaled every Monday."})
    fresh = client.post("/answer", json=q).json()
    assert fresh["cached"] is None and "Monday" in fresh["answer"]


def test_truncated_answers_are_not_cached(make_client):
    c = make_client(answer_max_tokens=3)
    first = c.post("/answer", json={"question": Q}).json()
    assert first["stop_reason"] == "max_tokens"
    assert c.post("/answer", json={"question": Q}).json()["cached"] is None


# --- the semantic cache -------------------------------------------------------------------


def test_semantic_cache_is_off_by_default(client):
    client.post("/answer", json={"question": Q})
    assert client.post("/answer", json={"question": "How long are idempotency keys kept?"}).json()["cached"] is None


def test_semantic_cache_reuses_similar_questions(make_client):
    c = make_client(semantic_cache_threshold=0.75)
    original = c.post("/answer", json={"question": Q}).json()
    similar = c.post("/answer", json={"question": "How long are idempotency keys kept?"}).json()
    assert similar["cached"] == "semantic" and similar["answer"] == original["answer"]
    assert c.get("/usage").json()["semantic_cache_hits"] == 1


def test_semantic_cache_can_serve_the_wrong_answer(make_client):
    """Why it's off by default: these two questions are *more* similar to
    our embedder than the legitimate paraphrase above, and need different
    answers."""
    c = make_client(semantic_cache_threshold=0.75)
    c.post("/answer", json={"question": "How many PTO days do I get?"})
    wrong = c.post("/answer", json={"question": "How many PTO days can I carry over?"}).json()
    assert wrong["cached"] == "semantic"
    assert "carry over" not in wrong["answer"]


# --- the ledger and the budget --------------------------------------------------------------


def test_every_llm_call_is_in_the_ledger(client):
    a = client.post("/answer", json={"question": Q}).json()
    usage = client.get("/usage").json()
    assert usage["llm_calls"] == 1
    assert usage["input_tokens"] == a["usage"]["input_tokens"]
    assert usage["cost_usd"] == pytest.approx(a["cost_usd"], abs=1e-6)
    assert usage["remaining_usd"] == pytest.approx(5.0 - a["cost_usd"], abs=1e-6)


def test_over_budget_requests_are_refused_before_the_llm_call(make_client):
    c = make_client(daily_budget_usd=0.0)
    resp = c.post("/answer", json={"question": Q})
    assert resp.status_code == 429 and "budget" in resp.json()["detail"]
    assert c.get("/usage").json()["llm_calls"] == 0


def test_the_worst_case_must_fit_and_cache_hits_are_always_served(make_client):
    # Worst case of one answer: ~700 input tokens at $4/M plus 512 output
    # tokens at $20/M, about $0.013. Its real cost is about $0.003.
    c = make_client(daily_budget_usd=0.015)
    assert c.post("/answer", json={"question": Q}).status_code == 200
    # $0.003 spent + a $0.013 worst case > $0.015, so the next new question
    # is refused, even though its real cost would have fitted...
    assert c.post("/answer", json={"question": "What is the chargeback fee?"}).status_code == 429
    # ...while a cached answer costs nothing and is still served.
    assert c.post("/answer", json={"question": Q}).json()["cached"] == "exact"
