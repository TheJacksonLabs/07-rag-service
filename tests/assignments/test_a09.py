"""Assignment 09: precise cache invalidation. Run with: pytest --assignment a09"""

import pytest

KETTLE = {"source": "office/kettle.md", "title": "Kettle", "text": "## Descaling\n\nThe kettle is descaled every Friday by facilities."}
PLANTS = {"source": "office/plants.md", "title": "Plants", "text": "## Watering\n\nThe office plants are watered every Tuesday by Sam."}
PRINTER = {"source": "office/printer.md", "title": "Printer", "text": "## Toner\n\nPrinter toner is replaced when the light turns orange."}

Q_KETTLE = "When is the kettle descaled?"
Q_PLANTS = "When are the office plants watered?"
Q_UNKNOWN = "Who cleans the office fridge?"


@pytest.fixture
def office(client, collection):
    def put(doc):
        resp = client.post("/documents", json={**doc, "collection": collection})
        assert resp.status_code == 201, resp.text

    def ask(question):
        # k=1: each prompt holds exactly one document, so it's unambiguous
        # which cached answers depend on which documents.
        resp = client.post("/answer", json={"question": question, "collection": collection, "k": 1})
        assert resp.status_code == 200, resp.text
        return resp.json()

    def delete(source):
        assert client.delete(f"/documents/{source}", params={"collection": collection}).status_code == 204

    for doc in (KETTLE, PLANTS, PRINTER):
        put(doc)
    return put, ask, delete


def test_answers_are_cached_as_before(office):
    put, ask, delete = office
    assert ask(Q_KETTLE)["cached"] is None
    assert ask(Q_KETTLE)["cached"] == "exact"


def test_updating_a_document_invalidates_only_answers_that_used_it(office):
    put, ask, delete = office
    assert "Friday" in ask(Q_KETTLE)["answer"]
    assert "Tuesday" in ask(Q_PLANTS)["answer"]

    put({**KETTLE, "text": "## Descaling\n\nThe kettle is descaled every Monday by facilities."})

    kettle = ask(Q_KETTLE)
    assert kettle["cached"] is None and "Monday" in kettle["answer"]
    plants = ask(Q_PLANTS)
    assert plants["cached"] == "exact" and "Tuesday" in plants["answer"]


def test_re_putting_an_unchanged_document_invalidates_nothing(office):
    put, ask, delete = office
    ask(Q_KETTLE)
    put(KETTLE)
    assert ask(Q_KETTLE)["cached"] == "exact"


def test_deleting_a_document_invalidates_answers_that_used_it(office):
    put, ask, delete = office
    ask(Q_KETTLE)
    ask(Q_PLANTS)
    delete(PLANTS["source"])
    assert ask(Q_PLANTS)["cached"] is None
    assert ask(Q_KETTLE)["cached"] == "exact"


def test_new_documents_invalidate_cached_refusals_only(office):
    put, ask, delete = office
    assert ask(Q_UNKNOWN)["refused"]
    assert ask(Q_UNKNOWN)["cached"] == "exact"
    ask(Q_KETTLE)

    put({"source": "office/fridge.md", "title": "Fridge", "text": "## Cleaning\n\nThe office fridge is cleaned by Priya every Thursday."})

    fresh = ask(Q_UNKNOWN)
    assert fresh["cached"] is None and not fresh["refused"] and "Priya" in fresh["answer"]
    assert ask(Q_KETTLE)["cached"] == "exact"


def test_updates_also_invalidate_refusals(office):
    put, ask, delete = office
    assert ask(Q_UNKNOWN)["refused"]
    put({**PRINTER, "text": PRINTER["text"] + "\n\nThe office fridge is cleaned by Priya every Thursday."})
    assert ask(Q_UNKNOWN)["cached"] is None


def test_other_collections_are_not_affected(client, collection, office):
    put, ask, delete = office
    q = {"question": "How long are idempotency keys remembered?"}
    client.post("/answer", json=q)
    put({**KETTLE, "text": "## Descaling\n\nThe kettle is descaled every Sunday."})
    assert client.post("/answer", json=q).json()["cached"] == "exact"
