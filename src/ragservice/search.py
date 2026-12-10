"""Searching the stored chunks.

Lesson 04: vector search with pgvector. (Keyword and hybrid search arrive in
lesson 05.)
"""

from dataclasses import dataclass

import psycopg

from ragservice.embeddings import Embedder


@dataclass(frozen=True)
class SearchResult:
    chunk_id: int
    source: str
    title: str
    heading: str
    content: str
    score: float  # higher is better; what it means depends on the method

    def embed_text(self) -> str:
        header = self.title if not self.heading else f"{self.title} / {self.heading}"
        return f"{header}\n{self.content}"


SELECT_RESULT = """
    SELECT c.id AS chunk_id, d.source, d.title, c.heading, c.content
"""


def vector_search(
    conn: psycopg.Connection, embedder: Embedder, query: str, k: int = 5, collection: str = "default"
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
    """
    q = embedder.embed([query], kind="query")[0]
    rows = conn.execute(
        SELECT_RESULT
        + """, 1 - (c.embedding <=> %(q)s) AS score
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE c.collection = %(collection)s
        ORDER BY c.embedding <=> %(q)s
        LIMIT %(k)s
        """,
        {"q": q, "collection": collection, "k": k},
    ).fetchall()
    return [SearchResult(**r) for r in rows]
