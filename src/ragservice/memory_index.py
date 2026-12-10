"""Brute-force vector search in memory.

Store every vector in one matrix; to search, multiply the matrix by the
query vector (one dot product per row) and keep the k best. With unit
vectors the dot product is cosine similarity.

This is exact, simple, and fast enough for thousands of vectors: 1,000
vectors of 512 floats is a 2 MB matrix and one matrix-vector product,
well under a millisecond. It's how you should start. Lesson 04 moves the
vectors into Postgres, for persistence, filtering and scale.
"""

from dataclasses import dataclass

import numpy as np

from ragservice.embeddings import Embedder


@dataclass(frozen=True)
class Hit:
    id: str
    score: float


class InMemoryIndex:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder
        self.ids: list[str] = []
        self.matrix = np.zeros((0, embedder.dim), dtype=np.float32)

    def add(self, ids: list[str], texts: list[str]) -> None:
        self.ids.extend(ids)
        self.matrix = np.vstack([self.matrix, self.embedder.embed(texts, kind="document")])

    def search(self, query: str, k: int = 5) -> list[Hit]:
        q = self.embedder.embed([query], kind="query")[0]
        scores = self.matrix @ q
        # argsort is ascending; stable sort plus negation keeps equal scores
        # in insertion order, so results are deterministic.
        order = np.argsort(-scores, kind="stable")[:k]
        return [Hit(self.ids[i], float(scores[i])) for i in order]
