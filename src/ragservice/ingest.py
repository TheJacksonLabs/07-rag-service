"""The ingest pipeline: documents in, searchable chunks out.

    python -m ragservice.ingest                       the corpus, into "default"
    python -m ragservice.ingest --collection fixed200 --chunker fixed --max-tokens 200

For each document: chunk it, embed the chunks, store document, chunks and
vectors. Two properties make it safe to run again and again:

- **Idempotent.** Each document stores a hash of everything that went into
  its chunks (text, title, chunker, embedder). Unchanged documents are
  skipped, so re-running the ingest costs nothing, which matters when
  embeddings are a paid API call.
- **Atomic per document.** A changed document's old chunks are deleted and
  the new ones inserted in one transaction; a search never sees half a
  document.
"""

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field

import psycopg

from ragservice.caching import invalidate_answers
from ragservice.chunking import Chunk, get_chunker
from ragservice.config import Settings
from ragservice.corpus import Document, load_corpus
from ragservice.db import connect
from ragservice.embeddings import Embedder, make_embedder

EMBED_BATCH = 64  # embedding APIs take batches; one call per chunk is slow and rate-limited


class IngestError(Exception):
    pass


@dataclass
class IngestReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    chunks: int = 0  # chunks written by this run

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.deleted)


def chunker_spec(name: str, max_tokens: int) -> str:
    """How a collection's chunker is recorded, e.g. "markdown(max_tokens=300)"."""
    return name if name == "whole" else f"{name}(max_tokens={max_tokens})"


def ensure_collection(conn: psycopg.Connection, name: str, chunker: str, embedder: str) -> None:
    """Create the collection, or check it was created with the same chunker
    and embedder. Mixing two embedders in one collection would make its
    vectors incomparable, and nothing else would notice."""
    conn.execute(
        "INSERT INTO collections (name, chunker, embedder) VALUES (%s, %s, %s) ON CONFLICT (name) DO NOTHING",
        (name, chunker, embedder),
    )
    row = conn.execute("SELECT chunker, embedder FROM collections WHERE name = %s", (name,)).fetchone()
    if (row["chunker"], row["embedder"]) != (chunker, embedder):
        raise IngestError(
            f"collection {name!r} uses {row['chunker']} / {row['embedder']}, not {chunker} / {embedder}; "
            "use another collection name, or delete this one first"
        )


def check_embedder(conn: psycopg.Connection, collection: str, embedder: Embedder) -> None:
    """Refuse to search a collection with a different embedder than the one
    that built it: the query vector and the stored vectors would live in
    different spaces, and the results would be quietly meaningless (lesson
    07: changing the embedder means rebuilding the collection)."""
    row = conn.execute("SELECT embedder FROM collections WHERE name = %s", (collection,)).fetchone()
    if row and row["embedder"] != embedder.name:
        raise IngestError(
            f"collection {collection!r} was built with {row['embedder']}, but the service embeds with "
            f"{embedder.name}; rebuild it (python -m ragservice.ingest --collection {collection} --recreate)"
        )


def content_hash(doc: Document, chunker: str, embedder: str) -> str:
    payload = json.dumps([doc.title, doc.text, doc.metadata, chunker, embedder], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def ingest_documents(
    conn: psycopg.Connection,
    docs: list[Document],
    embedder: Embedder,
    collection: str = "default",
    chunker_name: str = "markdown",
    max_tokens: int = 300,
    prune: bool = False,
) -> IngestReport:
    """Bring the collection up to date with `docs`. With prune=True, documents
    in the collection that aren't in `docs` are deleted (a full re-sync)."""
    spec = chunker_spec(chunker_name, max_tokens)
    params = {} if chunker_name == "whole" else {"max_tokens": max_tokens}
    chunker = get_chunker(chunker_name, **params)
    report = IngestReport()
    with conn.transaction():
        ensure_collection(conn, collection, spec, embedder.name)
    existing = {
        r["source"]: r["content_hash"]
        for r in conn.execute("SELECT source, content_hash FROM documents WHERE collection = %s", (collection,))
    }
    for doc in docs:
        digest = content_hash(doc, spec, embedder.name)
        if existing.get(doc.source) == digest:
            report.unchanged.append(doc.source)
            continue
        chunks = chunker(doc)
        vectors = _embed([c.embed_text() for c in chunks], embedder)
        with conn.transaction():
            _store(conn, collection, doc, digest, chunks, vectors)
        (report.updated if doc.source in existing else report.added).append(doc.source)
        report.chunks += len(chunks)
    if prune:
        gone = sorted(set(existing) - {d.source for d in docs})
        with conn.transaction():
            for source in gone:
                conn.execute("DELETE FROM documents WHERE collection = %s AND source = %s", (collection, source))
        report.deleted.extend(gone)
    if report.changed:
        with conn.transaction():
            conn.execute("UPDATE collections SET version = version + 1 WHERE name = %s", (collection,))
            # Assignment 09: precise cache invalidation.
            invalidate_answers(
                conn, collection, report.updated + report.deleted, bool(report.added or report.updated)
            )
    return report


def delete_collection(conn: psycopg.Connection, name: str) -> bool:
    """Delete a collection with all its documents and chunks."""
    with conn.transaction():
        return conn.execute("DELETE FROM collections WHERE name = %s RETURNING name", (name,)).fetchone() is not None


def delete_document(conn: psycopg.Connection, collection: str, source: str) -> bool:
    with conn.transaction():
        deleted = conn.execute(
            "DELETE FROM documents WHERE collection = %s AND source = %s RETURNING id", (collection, source)
        ).fetchone()
        if deleted:
            conn.execute("UPDATE collections SET version = version + 1 WHERE name = %s", (collection,))
            invalidate_answers(conn, collection, [source], content_added=False)
    return deleted is not None


def _embed(texts: list[str], embedder: Embedder):
    import numpy as np

    if not texts:
        return np.zeros((0, embedder.dim), dtype=np.float32)
    return np.vstack([embedder.embed(texts[i : i + EMBED_BATCH]) for i in range(0, len(texts), EMBED_BATCH)])


def _store(conn, collection: str, doc: Document, digest: str, chunks: list[Chunk], vectors) -> None:
    # Upsert the document row, then replace all of its chunks. Deleting and
    # re-inserting is simpler than diffing chunks, and the transaction makes
    # it invisible to readers.
    document_id = conn.execute(
        """
        INSERT INTO documents (collection, source, title, content, metadata, content_hash)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (collection, source) DO UPDATE
            SET title = EXCLUDED.title, content = EXCLUDED.content, metadata = EXCLUDED.metadata,
                content_hash = EXCLUDED.content_hash, ingested_at = now()
        RETURNING id
        """,
        (collection, doc.source, doc.title, doc.text, json.dumps(doc.metadata), digest),
    ).fetchone()["id"]
    conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO chunks (document_id, collection, ordinal, heading, content, token_count, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (document_id, collection, c.ordinal, c.heading, c.text, c.token_count, v)
                for c, v in zip(chunks, vectors)
            ],
        )


def main(argv: list[str] | None = None) -> int:
    settings = Settings.from_env()
    parser = argparse.ArgumentParser(prog="python -m ragservice.ingest")
    parser.add_argument("--collection", default="default")
    parser.add_argument("--chunker", default=settings.chunker)
    parser.add_argument("--max-tokens", type=int, default=settings.chunk_max_tokens)
    parser.add_argument("--corpus", default=settings.corpus_dir)
    parser.add_argument(
        "--recreate", action="store_true", help="delete the collection first (after changing chunker or embedder)"
    )
    args = parser.parse_args(argv)

    docs = load_corpus(args.corpus)
    with connect(settings.database_url) as conn:
        conn.autocommit = True  # transactions are explicit in ingest_documents
        if args.recreate:
            delete_collection(conn, args.collection)
        report = ingest_documents(
            conn, docs, make_embedder(settings), args.collection, args.chunker, args.max_tokens, prune=True
        )
    print(
        f"{args.collection}: {len(report.added)} added, {len(report.updated)} updated, "
        f"{len(report.unchanged)} unchanged, {len(report.deleted)} deleted; {report.chunks} chunks written"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
