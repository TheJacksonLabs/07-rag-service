"""The HTTP API: ingest, documents, search."""

DOC = {
    "source": "notes/coffee.md",
    "title": "Coffee machine",
    "text": "## Descaling\n\nThe coffee machine on floor 2 is descaled every Friday by facilities.",
}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_search(client):
    resp = client.post("/search", json={"query": "what is the on-call allowance per week", "k": 3, "mode": "vector"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "vector"
    assert len(body["results"]) == 3
    top = body["results"][0]
    assert set(top) == {"chunk_id", "source", "title", "heading", "content", "score"}
    assert (top["source"], top["heading"]) == ("engineering/on-call.md", "Compensation")
    assert "EUR 350 per week" in top["content"]


def test_search_defaults_to_hybrid(client):
    body = client.post("/search", json={"query": "what does ERR-5003 mean"}).json()
    assert body["mode"] == "hybrid" and len(body["results"]) == 5


def test_search_modes_and_rerank(client):
    q = "how much is the chargeback fee"
    for mode in ("vector", "keyword", "hybrid"):
        for rerank in (False, True):
            resp = client.post("/search", json={"query": q, "mode": mode, "rerank": rerank, "k": 3})
            assert resp.status_code == 200, resp.text
            assert len(resp.json()["results"]) == 3


def test_search_validation(client):
    for body in [
        {},
        {"query": ""},
        {"query": "x", "k": 0},
        {"query": "x", "k": 51},
        {"query": "x", "colection": "default"},  # typo: unknown fields are rejected
        {"query": "x", "collection": "Bad Name!"},
        {"query": "x", "mode": "telepathy"},
        {"query": "x", "rerank": "maybe"},
    ]:
        assert client.post("/search", json=body).status_code == 422, body


def test_document_lifecycle(client, collection):
    created = client.post("/documents", json={**DOC, "collection": collection})
    assert created.status_code == 201, created.text
    assert created.json() == {"source": DOC["source"], "title": DOC["title"], "chunks": 1, "metadata": {}, "changed": True}

    again = client.post("/documents", json={**DOC, "collection": collection})
    assert again.json()["changed"] is False

    listed = client.get("/documents", params={"collection": collection}).json()
    assert [d["source"] for d in listed] == [DOC["source"]]

    hits = client.post("/search", json={"query": "when is the coffee machine descaled", "collection": collection}).json()
    assert hits["results"][0]["source"] == DOC["source"]

    assert client.delete(f"/documents/{DOC['source']}", params={"collection": collection}).status_code == 204
    assert client.delete(f"/documents/{DOC['source']}", params={"collection": collection}).status_code == 404
    assert client.get("/documents", params={"collection": collection}).json() == []


def test_document_validation(client, collection):
    for bad in [
        {**DOC, "source": "../../etc/passwd"},
        {**DOC, "source": "notes/coffee.txt"},
        {**DOC, "text": ""},
        {**DOC, "extra": 1},
    ]:
        assert client.post("/documents", json={**bad, "collection": collection}).status_code == 422, bad


def test_ingest_endpoint(client, collection):
    first = client.post("/ingest", json={"collection": collection, "chunker": "whole"})
    assert first.status_code == 200, first.text
    body = first.json()
    assert len(body["added"]) == 81 and body["chunks"] == 81
    second = client.post("/ingest", json={"collection": collection, "chunker": "whole"}).json()
    assert len(second["unchanged"]) == 81 and second["chunks"] == 0
    # A collection can't change its chunker.
    conflict = client.post("/ingest", json={"collection": collection, "chunker": "fixed"})
    assert conflict.status_code == 409


def test_a_collection_built_by_another_embedder_is_refused(client, collection, conn):
    client.post("/documents", json={**DOC, "collection": collection})
    conn.execute("UPDATE collections SET embedder = 'hashing-v1-512' WHERE name = %s", (collection,))
    for path, body in [("/search", {"query": "coffee"}), ("/answer", {"question": "coffee?"})]:
        resp = client.post(path, json={**body, "collection": collection})
        assert resp.status_code == 409 and "--recreate" in resp.json()["detail"], path


def test_an_llm_outage_is_a_503_not_a_500(client):
    from ragservice.llm import FakeLLM, LLMError

    class Down(FakeLLM):
        def complete(self, system, messages, max_tokens):
            raise LLMError("overloaded", retryable=True)

    class Rejecting(FakeLLM):
        def complete(self, system, messages, max_tokens):
            raise LLMError("invalid x-api-key", retryable=False)

    for llm, status in [(Down(), 503), (Rejecting(), 502)]:
        client.app.state.llm = llm
        resp = client.post("/answer", json={"question": "How long are idempotency keys remembered?", "cache": False})
        assert resp.status_code == status, resp.text
