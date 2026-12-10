"""Searching the stored chunks: by vector, by keyword, or both.

    vector   pgvector nearest neighbours (lesson 04)
    keyword  Postgres full-text search (lesson 05)
    hybrid   both, fused with reciprocal rank fusion (lesson 05)

and optionally a reranker over the hybrid candidates.
"""

import json
from dataclasses import dataclass, field
from typing import Literal

import psycopg

from ragservice.embeddings import Embedder
from ragservice.fusion import fuse_linear, rrf
from ragservice.rerank import Reranker
from ragservice.search_types import SearchResult

__all__ = ["SearchConfig", "SearchResult", "keyword_search", "search", "vector_search"]


SELECT_RESULT = """
    SELECT c.id AS chunk_id, d.source, d.title, c.heading, c.content
"""


# Conditions every retriever applies, in SQL, so filtered-out chunks never
# take one of the k places.
FILTERS = """
          -- Boss: an outdated document is never retrieved unless asked for.
          AND (%(sup)s OR NOT d.metadata ? 'superseded_by')
          -- Assignment 04: starts_with, not LIKE: wildcard characters in a prefix are literal.
          AND (%(prefix)s::text IS NULL OR starts_with(d.source, %(prefix)s::text))
          -- Assignment 04: jsonb containment: the document has all of these tags.
          AND (%(tags)s::jsonb IS NULL OR d.metadata @> %(tags)s::jsonb)
"""


def _filter_params(include_superseded: bool, source_prefix: str | None, tags: list[str] | None) -> dict:
    return {
        "sup": include_superseded,
        "prefix": source_prefix,
        "tags": json.dumps({"tags": tags}) if tags else None,
    }


def vector_search(
    conn: psycopg.Connection,
    embedder: Embedder,
    query: str,
    k: int = 5,
    collection: str = "default",
    source_prefix: str | None = None,
    tags: list[str] | None = None,
    include_superseded: bool = False,
) -> list[SearchResult]:
    """The k chunks whose embeddings are closest to the query's.

    `<=>` is pgvector's cosine *distance* operator: 1 - cosine similarity,
    so 0 is identical and smaller is closer. ORDER BY distance LIMIT k is
    exactly the shape the HNSW index can answer without looking at every
    row. (Don't add a tie-breaker like `, c.id` to the ORDER BY: the index
    can only produce rows in distance order, so the planner would fall back
    to computing every distance and sorting.) The score returned is the
    similarity (1 - distance), so higher is better, like every other score
    in this service.

    Filters (assignment 04, boss) are applied while the index is scanned:
    pgvector's iterative index scan (on by default in pgvector 1.0; set
    hnsw.iterative_scan on 0.8) keeps walking the graph until k rows pass.
    """
    q = embedder.embed([query], kind="query")[0]
    rows = conn.execute(
        SELECT_RESULT
        + """, 1 - (c.embedding <=> %(q)s) AS score
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE c.collection = %(collection)s
        """
        + FILTERS
        + """
        ORDER BY c.embedding <=> %(q)s
        LIMIT %(k)s
        """,
        {"q": q, "collection": collection, "k": k, **_filter_params(include_superseded, source_prefix, tags)},
    ).fetchall()
    return [SearchResult(**r) for r in rows]


def keyword_search(
    conn: psycopg.Connection,
    query: str,
    k: int = 5,
    collection: str = "default",
    source_prefix: str | None = None,
    tags: list[str] | None = None,
    include_superseded: bool = False,
) -> list[SearchResult]:
    """Chunks that share words with the query, best first.

    Postgres turns the query into lexemes with the same 'english'
    configuration as the stored tsvectors, and we OR them together: a
    question is not a list of required words, and with AND ("&", what
    websearch_to_tsquery does) a single word missing from the chunk, like
    "what" or "happens", would exclude it. The GIN index finds the chunks
    containing any of the lexemes; ts_rank orders them by how often and
    where (heading weight A beats body weight B) the words occur.

    Lexemes are quoted (quote_literal) before going back into to_tsquery,
    so characters like ':' or '&' in user input can't change the query.
    """
    rows = conn.execute(
        SELECT_RESULT
        + """, ts_rank(c.tsv, q.query, 1) AS score
        FROM chunks c JOIN documents d ON d.id = c.document_id,
             (SELECT to_tsquery('simple', coalesce(string_agg(quote_literal(lexeme), ' | '), '')) AS query
              FROM unnest(tsvector_to_array(to_tsvector('english', %(query)s))) AS lexeme) AS q
        WHERE c.collection = %(collection)s AND c.tsv @@ q.query
        """
        + FILTERS
        + """
        ORDER BY score DESC, c.id
        LIMIT %(k)s
        """,
        {"query": query, "collection": collection, "k": k, **_filter_params(include_superseded, source_prefix, tags)},
    ).fetchall()
    return [SearchResult(**r) for r in rows]


Mode = Literal["vector", "keyword", "hybrid"]


@dataclass(frozen=True)
class SearchConfig:
    """Everything that decides what a search returns. The eval harness
    (lesson 07) compares these."""

    mode: Mode = "hybrid"
    k: int = 5
    # How many results each retriever contributes before fusion and
    # reranking. More candidates: better recall, more work.
    candidates: int = 30
    rrf_k: int = 60
    rerank: bool = False
    # Assignment 05: "linear" fuses normalised scores, weighted.
    fusion: Literal["rrf", "linear"] = "rrf"
    vector_weight: float = 0.5  # with linear fusion; keyword gets the rest
    # Assignment 04: filters.
    source_prefix: str | None = None
    tags: tuple[str, ...] | None = None
    # Boss: superseded documents are left out unless this is set.
    include_superseded: bool = False
    extra: dict = field(default_factory=dict)  # room for experiments


def search(
    conn: psycopg.Connection,
    embedder: Embedder,
    query: str,
    config: SearchConfig = SearchConfig(),
    collection: str = "default",
    reranker: Reranker | None = None,
) -> list[SearchResult]:
    filters = {
        "source_prefix": config.source_prefix,
        "tags": list(config.tags) if config.tags else None,
        "include_superseded": config.include_superseded,
    }
    if config.mode == "vector":
        results = vector_search(conn, embedder, query, max(config.k, config.candidates), collection, **filters)
    elif config.mode == "keyword":
        results = keyword_search(conn, query, max(config.k, config.candidates), collection, **filters)
    elif config.mode == "hybrid":
        lists = [
            vector_search(conn, embedder, query, config.candidates, collection, **filters),
            keyword_search(conn, query, config.candidates, collection, **filters),
        ]
        if config.fusion == "linear":
            results = fuse_linear(lists, [config.vector_weight, 1 - config.vector_weight])
        else:
            results = rrf(lists, k=config.rrf_k)
    else:
        raise ValueError(f"unknown search mode {config.mode!r}")
    if config.rerank:
        if reranker is None:
            raise ValueError("rerank=True needs a reranker")
        results = reranker.rerank(query, results)
    return results[: config.k]
