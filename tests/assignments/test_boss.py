"""Boss: production answers. Run with: pytest --assignment boss

Everything goes through the HTTP API, like a real client would."""

import pytest

from ragservice.corpus import load_corpus
from ragservice.evals.dataset import load_eval_set, normalize, validate

from conftest import ROOT

HOLDOUT = load_eval_set(ROOT / "eval" / "holdout.jsonl")
SUPERSEDED = {d.source for d in load_corpus() if "superseded_by" in d.metadata}
CAP = 0.012  # USD per question in the held-out run


def sources_of(resp) -> list[str]:
    return [r["source"] for r in resp.json()["results"]]


# --- part A: superseded documents ------------------------------------------------------


def test_the_corpus_has_superseded_documents():
    assert SUPERSEDED == {"handbook/expenses-2025.md", "handbook/pto-policy-2025.md"}


@pytest.mark.parametrize("mode", ["vector", "keyword", "hybrid"])
def test_search_leaves_out_superseded_documents(client, mode):
    for q in ["meal limit when travelling", "how many PTO days can I carry over", "expense claim deadline"]:
        resp = client.post("/search", json={"query": q, "k": 20, "mode": mode})
        assert resp.status_code == 200, resp.text
        assert not SUPERSEDED & set(sources_of(resp)), (mode, q)
        if mode != "keyword":  # keyword search only returns chunks sharing a word
            # Filtered in the query, not afterwards: all k places are filled.
            assert len(sources_of(resp)) == 20, (mode, q)


def test_include_superseded_brings_them_back(client):
    resp = client.post("/search", json={"query": "meal limit when travelling", "k": 10, "include_superseded": True})
    assert "handbook/expenses-2025.md" in sources_of(resp)


def test_reranked_search_too(client):
    resp = client.post("/search", json={"query": "PTO carry over expiry", "k": 10, "rerank": True})
    assert not SUPERSEDED & set(sources_of(resp))


def test_answers_quote_the_current_policy(client):
    cases = {
        "How many days of paid time off does a full-time employee get per year?": "27 days",
        "When do carried-over PTO days expire?": "31 March",
        "What is the meal limit per day on a business trip?": "EUR 60",
    }
    for question, fact in cases.items():
        body = client.post("/answer", json={"question": question}).json()
        assert fact in body["answer"], (question, body["answer"])
        assert not SUPERSEDED & set(body["sources"])


def test_documents_added_through_the_api_can_be_superseded(client, collection):
    old = {"source": "rules/old.md", "title": "Old rules", "text": "## Coffee\n\nCoffee is free on Mondays.",
           "metadata": {"superseded_by": "rules/new.md"}}
    new = {"source": "rules/new.md", "title": "New rules", "text": "## Coffee\n\nCoffee is free on Fridays."}
    for doc in (old, new):
        assert client.post("/documents", json={**doc, "collection": collection}).status_code == 201
    resp = client.post("/search", json={"query": "when is coffee free", "collection": collection})
    assert sources_of(resp) == ["rules/new.md"]
    answer = client.post("/answer", json={"question": "When is coffee free?", "collection": collection}).json()
    assert "Fridays" in answer["answer"]


def test_the_cache_keeps_the_two_apart(client):
    q = "What was the meal limit per day in the 2025 expenses policy?"
    client.post("/answer", json={"question": q, "include_superseded": True})
    second = client.post("/answer", json={"question": q})
    assert second.json()["cached"] is None


def test_include_superseded_is_validated(client):
    for path, body in [("/search", {"query": "x", "include_superseded": "maybe"}),
                       ("/answer", {"question": "x", "include_superseded": "maybe"})]:
        assert client.post(path, json=body).status_code == 422


# --- part B: a cost cap per request ------------------------------------------------------


def test_the_cap_is_never_exceeded_and_shrinks_the_context(client):
    q = "What is the weekly allowance for the primary on-call engineer?"
    free = client.post("/answer", json={"question": q, "cache": False}).json()
    capped = client.post("/answer", json={"question": q, "max_cost_usd": CAP, "cache": False}).json()
    assert free["cost_usd"] > 0 and capped["cost_usd"] <= CAP
    assert len(capped["sources"]) < len(free["sources"])
    assert "EUR 350" in capped["answer"]


def test_worst_case_fits_the_cap(client):
    """The cap is about the worst case: input tokens plus the full answer
    budget, checked before the LLM call, like the daily budget."""
    body = client.post("/answer", json={"question": "How long are idempotency keys remembered?", "max_cost_usd": CAP}).json()
    input_cost = body["usage"]["input_tokens"] * 4 / 1_000_000
    max_output_cost = 512 * 20 / 1_000_000
    assert input_cost + max_output_cost <= CAP


def test_the_cap_drops_only_the_lowest_ranked_sources_it_must(client):
    q = "What is the weekly allowance for the primary on-call engineer?"
    free = client.post("/answer", json={"question": q, "cache": False}).json()
    worst = free["usage"]["input_tokens"] * 4 / 1_000_000 + 512 * 20 / 1_000_000
    # The full context fits: nothing is dropped.
    fits = client.post("/answer", json={"question": q, "max_cost_usd": worst + 1e-9, "cache": False}).json()
    assert fits["sources"] == free["sources"]
    # A hair less: the lowest-ranked source goes, and only that one.
    tight = client.post("/answer", json={"question": q, "max_cost_usd": worst - 1e-7, "cache": False}).json()
    assert tight["sources"] == free["sources"][:-1]


def test_a_cap_too_small_for_any_answer_is_402(client):
    resp = client.post("/answer", json={"question": "How long are idempotency keys remembered?", "max_cost_usd": 0.005})
    assert resp.status_code == 402
    assert client.get("/usage").json()["llm_calls"] == 0


def test_cap_validation(client):
    for cap in [0, -1, "cheap"]:
        assert client.post("/answer", json={"question": "x", "max_cost_usd": cap}).status_code == 422


def test_the_cap_is_part_of_the_cache_key(client):
    q = "How long are idempotency keys remembered?"
    client.post("/answer", json={"question": q})
    assert client.post("/answer", json={"question": q, "max_cost_usd": CAP}).json()["cached"] is None


# --- part C: the held-out eval, end to end --------------------------------------------------


def test_the_holdout_set_is_valid():
    assert validate(HOLDOUT, load_corpus()) == []
    assert len(HOLDOUT) == 25


@pytest.fixture(scope="module")
def holdout_run(corpus_db):
    from fastapi.testclient import TestClient

    from conftest import clear_caches_and_ledger
    from ragservice.config import Settings
    from ragservice.main import create_app

    clear_caches_and_ledger(corpus_db)
    with TestClient(create_app(Settings(database_url=corpus_db, llm_provider="fake"))) as c:
        responses = []
        for item in HOLDOUT:
            resp = c.post("/answer", json={"question": item.question, "max_cost_usd": CAP})
            assert resp.status_code == 200, (item.id, resp.text)
            responses.append(resp.json())
        usage = c.get("/usage").json()
    return list(zip(HOLDOUT, responses)), usage


def test_holdout_answers_are_correct(holdout_run):
    pairs, _ = holdout_run
    answerable = [(i, r) for i, r in pairs if i.answerable]
    correct = sum(
        (not r["refused"]) and all(normalize(f) in normalize(r["answer"]) for f in i.answer) for i, r in answerable
    )
    assert correct / len(answerable) >= 0.8, f"{correct}/{len(answerable)} correct"


def test_holdout_refusals(holdout_run):
    pairs, _ = holdout_run
    right = sum(r["refused"] != i.answerable for i, r in pairs)
    assert right / len(pairs) >= 0.84, f"{right}/{len(pairs)} refused (or not) correctly"
    assert all(r["refused"] for i, r in pairs if not i.answerable), "an unanswerable question was answered"


def test_holdout_retrieval(holdout_run):
    pairs, _ = holdout_run
    found = [
        any(s in r["sources"] for ev in i.evidence for s in ev.sources) for i, r in pairs if i.answerable
    ]
    assert sum(found) / len(found) >= 0.9


def test_holdout_never_uses_superseded_documents(holdout_run):
    pairs, _ = holdout_run
    assert not any(SUPERSEDED & set(r["sources"]) for _, r in pairs)


def test_holdout_cost(holdout_run):
    pairs, usage = holdout_run
    assert all(0 < r["cost_usd"] <= CAP for i, r in pairs if not r["refused"])
    # The ledger agrees with what the responses reported, to the micro-dollar.
    assert usage["cost_usd"] == pytest.approx(sum(r["cost_usd"] for _, r in pairs), abs=1e-5)
    assert usage["llm_calls"] == sum(1 for _, r in pairs if r["cost_usd"] > 0)
    assert usage["cost_usd"] <= 0.06, usage
