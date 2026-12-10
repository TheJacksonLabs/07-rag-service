"""What an embedder looks like to the rest of the service."""

from typing import Literal, Protocol

import numpy as np

# Some embedding models embed questions and documents differently
# ("asymmetric" models): a short question and the long passage that answers
# it should land close together even though they look nothing alike. So
# callers always say which one they're embedding.
Kind = Literal["document", "query"]


class Embedder(Protocol):
    name: str  # identifies the model; stored with every vector
    dim: int

    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray:
        """One row per text, shape (len(texts), dim), float32, each row
        either unit length or all zeros (for text with nothing to embed)."""
        ...


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity: the angle between two vectors, ignoring length.
    1 means same direction, 0 unrelated, -1 opposite. For unit vectors it's
    just the dot product, which is why embedders normalise."""
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))
