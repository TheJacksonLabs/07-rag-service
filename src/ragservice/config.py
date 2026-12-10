"""Configuration, read from environment variables (as in repo 02).

Every setting has a default that works offline, so `pytest` and the lessons
need no configuration at all.
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # LLM: "auto" uses Claude when ANTHROPIC_API_KEY is set and the offline
    # fake otherwise. "fake" and "anthropic" force one or the other.
    llm_provider: str = "auto"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "low"
    # Embeddings: "hashing" (local, offline) or "voyage" (needs VOYAGE_API_KEY).
    embedder: str = "hashing"
    embedding_dim: int = 512

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            llm_provider=os.environ.get("RAG_LLM_PROVIDER", "auto"),
            llm_model=os.environ.get("RAG_LLM_MODEL", "claude-opus-5-5"),
            llm_effort=os.environ.get("RAG_LLM_EFFORT", "low"),
            embedder=os.environ.get("RAG_EMBEDDER", "hashing"),
        )
