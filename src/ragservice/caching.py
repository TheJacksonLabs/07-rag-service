"""Caches: embeddings, exact answers, and similar ("semantic") answers.

The cheapest LLM call is the one you don't make. Three caches, from safe
to risky:

1. **Embedding cache.** Same text + same model = same vector, always. No
   staleness, no wrong answers; it only saves embedding calls. Worth it
   for a paid, remote embedder, and not for the local hashing one, which is
   faster to recompute than to look up (measure!).
2. **Exact answer cache.** Same question, same collection version, same
   settings = same answer. Safe as long as the key really contains
   everything the answer depends on, and invalidated when the documents
   change.
3. **Semantic cache.** A *similar* question was answered before: reuse
   that answer. Many more hits, and a new failure mode: two questions can
   be similar and still need different answers ("How many PTO days do I
   get?" / "How many PTO days can I carry over?"). Off unless you've
   measured that your threshold doesn't produce wrong answers.
"""

import hashlib
import json
import re

import numpy as np
from psycopg_pool import ConnectionPool

from ragservice.embeddings import Embedder, Kind


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CachedEmbedder:
    """An Embedder that remembers every vector it has computed, in Postgres.

    It *is* an Embedder (same name and dim as the one it wraps, because the
    vectors are identical), so nothing else changes."""

    def __init__(self, inner: Embedder, pool: ConnectionPool):
        self.inner, self.pool = inner, pool
        self.name, self.dim = inner.name, inner.dim
        self.hits = self.misses = 0

    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray:
        hashes = [text_hash(t) for t in texts]
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT text_hash, embedding FROM embedding_cache WHERE embedder = %s AND kind = %s AND text_hash = ANY(%s)",
                (self.name, kind, hashes),
            ).fetchall()
            found = {r["text_hash"]: r["embedding"].to_numpy() for r in rows}
            missing = sorted({(h, t) for h, t in zip(hashes, texts) if h not in found})
            if missing:
                vectors = self.inner.embed([t for _, t in missing], kind)
                with conn.cursor() as cur:
                    cur.executemany(
                        "INSERT INTO embedding_cache (embedder, kind, text_hash, embedding) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT DO NOTHING",
                        [(self.name, kind, h, v) for (h, _), v in zip(missing, vectors)],
                    )
                found.update({h: v for (h, _), v in zip(missing, vectors)})
        self.hits += len(texts) - len(missing)
        self.misses += len(missing)
        return np.vstack([found[h] for h in hashes]).astype(np.float32) if texts else np.zeros((0, self.dim), np.float32)


def normalize_question(question: str) -> str:
    """Questions that differ only in case, spacing or a trailing question
    mark are the same question."""
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip("?!. ")


def answer_key(collection: str, version: int, question: str, settings: dict) -> str:
    """Everything that determines an answer goes into the key: the question,
    the collection *and its version* (documents changed → new key), and
    every setting that changes retrieval or generation, including the
    model. Forget one, and the cache serves answers produced under
    different rules."""
    payload = json.dumps(
        {"c": collection, "v": version, "q": normalize_question(question), "s": settings}, sort_keys=True
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def collection_version(conn, collection: str) -> int | None:
    row = conn.execute("SELECT version FROM collections WHERE name = %s", (collection,)).fetchone()
    return row["version"] if row else None


def get_exact(conn, key: str, max_age_seconds: int) -> dict | None:
    row = conn.execute(
        """
        UPDATE answer_cache SET hits = hits + 1
        WHERE key = %s AND created_at > now() - make_interval(secs => %s)
        RETURNING response
        """,
        (key, max_age_seconds),
    ).fetchone()
    return row["response"] if row else None


def get_semantic(
    conn, collection: str, version: int, settings_key: str, question_vector, threshold: float, max_age_seconds: int
) -> dict | None:
    """The cached answer to the most similar question, if it's similar
    enough. Same collection version and settings only: a similar question
    answered under other settings or older documents doesn't count."""
    row = conn.execute(
        """
        SELECT key, response, 1 - (question_embedding <=> %(q)s) AS similarity
        FROM answer_cache
        WHERE collection = %(c)s
          AND response->>'_settings' = %(s)s
          AND created_at > now() - make_interval(secs => %(age)s)
        ORDER BY question_embedding <=> %(q)s
        LIMIT 1
        """,
        {"q": question_vector, "c": collection, "v": version, "s": settings_key, "age": max_age_seconds},
    ).fetchone()
    if row is None or row["similarity"] < threshold:
        return None
    conn.execute("UPDATE answer_cache SET hits = hits + 1 WHERE key = %s", (row["key"],))
    return row["response"]


def put(conn, key: str, collection: str, version: int, question: str, question_vector, response: dict, sources: list[str], refused: bool) -> None:
    conn.execute(
        """
        INSERT INTO answer_cache (key, collection, collection_version, question, question_embedding, response, sources, refused)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (key) DO UPDATE SET response = EXCLUDED.response, sources = EXCLUDED.sources,
            refused = EXCLUDED.refused, created_at = now(), hits = 0
        """,
        (key, collection, version, question, question_vector, json.dumps(response), sources, refused),
    )



def invalidate_answers(conn, collection: str, changed_sources: list[str], content_added: bool) -> int:
    """Assignment 09. Delete the cached answers a change could make wrong:
    those whose prompt included a changed or deleted document, and, when
    content was added or changed, every cached refusal (the new text may
    answer it). Returns how many entries were deleted."""
    deleted = 0
    if changed_sources:
        deleted += conn.execute(
            "DELETE FROM answer_cache WHERE collection = %s AND sources && %s::text[]",
            (collection, changed_sources),
        ).rowcount
    if content_added:
        deleted += conn.execute(
            "DELETE FROM answer_cache WHERE collection = %s AND refused", (collection,)
        ).rowcount
    return deleted
