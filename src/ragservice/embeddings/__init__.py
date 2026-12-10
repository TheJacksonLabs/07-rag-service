"""Embedders: text in, vectors out. See base.py."""

from ragservice.config import Settings
from ragservice.embeddings.base import Embedder, Kind, cosine
from ragservice.embeddings.hashing import HashingEmbedder

__all__ = ["Embedder", "HashingEmbedder", "Kind", "cosine", "make_embedder"]


def make_embedder(settings: Settings) -> Embedder:
    if settings.embedder == "hashing":
        return HashingEmbedder(dim=settings.embedding_dim)
    if settings.embedder == "voyage":
        from ragservice.embeddings.voyage import VoyageEmbedder

        return VoyageEmbedder(dim=settings.embedding_dim)
    raise ValueError(f"unknown embedder {settings.embedder!r} (want hashing or voyage)")
