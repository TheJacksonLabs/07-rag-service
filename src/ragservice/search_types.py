"""The result type every retriever, fuser and reranker shares."""

from dataclasses import dataclass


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
