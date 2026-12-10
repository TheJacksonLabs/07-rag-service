"""The ingest pipeline: idempotent, atomic per document, one embedder and
chunker per collection."""

import numpy as np
import pytest

from ragservice.chunking import markdown_sections
from ragservice.corpus import Document, load_corpus
from ragservice.embeddings import HashingEmbedder
from ragservice.ingest import IngestError, delete_document, ingest_documents

E = HashingEmbedder()
DOCS = load_corpus()[:5]


def version(conn, collection) -> int:
    return conn.execute("SELECT version FROM collections WHERE name = %s", (collection,)).fetchone()["version"]


def test_first_ingest_adds_everything(conn, collection):
    report = ingest_documents(conn, DOCS, E, collection)
    assert report.added == [d.source for d in DOCS]
    assert report.chunks == sum(len(markdown_sections(d)) for d in DOCS)
    rows = conn.execute(
        "SELECT count(*) AS n FROM chunks WHERE collection = %s", (collection,)
    ).fetchone()
    assert rows["n"] == report.chunks
    assert version(conn, collection) == 1


def test_stored_chunks_match_the_chunker_and_the_embedder(conn, collection):
    ingest_documents(conn, DOCS[:1], E, collection)
    rows = conn.execute(
        "SELECT ordinal, heading, content, token_count, embedding FROM chunks WHERE collection = %s ORDER BY ordinal",
        (collection,),
    ).fetchall()
    expected = markdown_sections(DOCS[0])
    assert [(r["ordinal"], r["heading"], r["content"], r["token_count"]) for r in rows] == [
        (c.ordinal, c.heading, c.text, c.token_count) for c in expected
    ]
    stored = np.vstack([r["embedding"].to_numpy() for r in rows])
    assert stored.shape == (len(expected), 512)
    assert np.allclose(stored, E.embed([c.embed_text() for c in expected]), atol=1e-6)


def test_reingesting_unchanged_documents_does_nothing(conn, collection):
    ingest_documents(conn, DOCS, E, collection)
    ids_before = [r["id"] for r in conn.execute("SELECT id FROM chunks WHERE collection = %s ORDER BY id", (collection,))]
    report = ingest_documents(conn, DOCS, E, collection)
    assert report.unchanged == [d.source for d in DOCS] and report.chunks == 0 and not report.changed
    ids_after = [r["id"] for r in conn.execute("SELECT id FROM chunks WHERE collection = %s ORDER BY id", (collection,))]
    assert ids_after == ids_before, "nothing was rewritten"
    assert version(conn, collection) == 1


def test_a_changed_document_is_replaced(conn, collection):
    ingest_documents(conn, DOCS, E, collection)
    changed = Document(DOCS[0].source, DOCS[0].title, "## New\n\nCompletely new text.\n")
    report = ingest_documents(conn, [changed, *DOCS[1:]], E, collection)
    assert report.updated == [DOCS[0].source] and report.chunks == 1
    contents = [
        r["content"]
        for r in conn.execute(
            "SELECT c.content FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE d.collection = %s AND d.source = %s",
            (collection, DOCS[0].source),
        )
    ]
    assert contents == ["Completely new text."]
    assert version(conn, collection) == 2


def test_prune_deletes_documents_that_are_gone(conn, collection):
    ingest_documents(conn, DOCS, E, collection)
    report = ingest_documents(conn, DOCS[1:], E, collection, prune=True)
    assert report.deleted == [DOCS[0].source]
    sources = [r["source"] for r in conn.execute("SELECT source FROM documents WHERE collection = %s ORDER BY source", (collection,))]
    assert sources == [d.source for d in DOCS[1:]]
    # Without prune, a partial ingest leaves other documents alone.
    report = ingest_documents(conn, DOCS[1:2], E, collection)
    assert report.deleted == [] and report.unchanged == [DOCS[1].source]


def test_a_collection_keeps_its_chunker_and_embedder(conn, collection):
    ingest_documents(conn, DOCS[:1], E, collection, "markdown", 300)
    with pytest.raises(IngestError):
        ingest_documents(conn, DOCS[:1], E, collection, "fixed", 300)
    with pytest.raises(IngestError):
        ingest_documents(conn, DOCS[:1], HashingEmbedder(dim=256), collection)
    with pytest.raises(IngestError):
        ingest_documents(conn, DOCS[:1], E, collection, "markdown", 150)


def test_delete_document_cascades_to_chunks(conn, collection):
    ingest_documents(conn, DOCS[:2], E, collection)
    assert delete_document(conn, collection, DOCS[0].source)
    assert not delete_document(conn, collection, DOCS[0].source)
    n = conn.execute("SELECT count(*) AS n FROM chunks c JOIN documents d ON d.id = c.document_id WHERE d.source = %s AND d.collection = %s", (DOCS[0].source, collection)).fetchone()["n"]
    assert n == 0
    assert version(conn, collection) == 2


def test_the_vector_column_rejects_the_wrong_dimension(conn, collection):
    import psycopg

    ingest_documents(conn, DOCS[:1], E, collection)
    doc_id = conn.execute("SELECT id FROM documents WHERE collection = %s", (collection,)).fetchone()["id"]
    with pytest.raises(psycopg.errors.DataException):
        conn.execute(
            "INSERT INTO chunks (document_id, collection, ordinal, content, token_count, embedding) VALUES (%s, %s, 99, 'x', 1, %s)",
            (doc_id, collection, np.ones(384, dtype=np.float32)),
        )
