"""Configuration, read from environment variables (as in repo 02).

Every setting has a default that works offline, so `pytest` and the lessons
need no configuration at all.
"""

import os
from dataclasses import dataclass

from ragservice.corpus import DEFAULT_CORPUS_DIR

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@localhost:55433/ragservice"


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    corpus_dir: str = str(DEFAULT_CORPUS_DIR)
    # How POST /ingest and `python -m ragservice.ingest` chunk documents.
    chunker: str = "markdown"
    chunk_max_tokens: int = 300
    # LLM: "auto" uses Claude when ANTHROPIC_API_KEY is set and the offline
    # fake otherwise. "fake" and "anthropic" force one or the other.
    llm_provider: str = "auto"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "low"
    # Embeddings: "hashing" (local, offline) or "voyage" (needs VOYAGE_API_KEY).
    embedder: str = "hashing"
    # Must match the vector(512) column in the migrations.
    embedding_dim: int = 512
    # Used when a search asks for rerank: "lexical" (offline) or "llm".
    reranker: str = "lexical"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
            corpus_dir=os.environ.get("RAG_CORPUS_DIR", str(DEFAULT_CORPUS_DIR)),
            chunker=os.environ.get("RAG_CHUNKER", "markdown"),
            chunk_max_tokens=int(os.environ.get("RAG_CHUNK_MAX_TOKENS", 300)),
            llm_provider=os.environ.get("RAG_LLM_PROVIDER", "auto"),
            llm_model=os.environ.get("RAG_LLM_MODEL", "claude-opus-5-5"),
            llm_effort=os.environ.get("RAG_LLM_EFFORT", "low"),
            embedder=os.environ.get("RAG_EMBEDDER", "hashing"),
            reranker=os.environ.get("RAG_RERANKER", "lexical"),
        )
