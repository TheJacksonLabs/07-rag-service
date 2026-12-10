"""Request and response bodies (Pydantic), as in repo 02."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CollectionName = Field(default="default", pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")


class Strict(BaseModel):
    # Unknown fields are a 422, not silently ignored: a typo like "colection"
    # should fail loudly instead of searching the default collection.
    model_config = ConfigDict(extra="forbid")


class IngestRequest(Strict):
    collection: str = CollectionName
    chunker: Literal["whole", "fixed", "markdown"] = "markdown"
    max_tokens: int = Field(default=300, ge=20, le=2000)


class IngestResponse(BaseModel):
    collection: str
    added: list[str]
    updated: list[str]
    unchanged: list[str]
    deleted: list[str]
    chunks: int


class DocumentIn(Strict):
    collection: str = CollectionName
    source: str = Field(min_length=1, max_length=300, pattern=r"^[A-Za-z0-9][A-Za-z0-9_./-]*\.md$")
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=200_000)
    metadata: dict[str, str | list[str]] = {}
    chunker: Literal["whole", "fixed", "markdown"] = "markdown"
    max_tokens: int = Field(default=300, ge=20, le=2000)


class DocumentOut(BaseModel):
    source: str
    title: str
    chunks: int
    metadata: dict


class DocumentWritten(DocumentOut):
    changed: bool  # false if the document was already stored exactly like this


class SearchRequest(Strict):
    query: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=5, ge=1, le=50)
    collection: str = CollectionName
    mode: Literal["vector", "keyword", "hybrid"] = "hybrid"
    rerank: bool = False


class SearchHit(BaseModel):
    chunk_id: int
    source: str
    title: str
    heading: str
    content: str
    score: float


class SearchResponse(BaseModel):
    mode: str
    results: list[SearchHit]


class AnswerRequest(Strict):
    question: str = Field(min_length=1, max_length=1000)
    collection: str = CollectionName
    k: int = Field(default=5, ge=1, le=20)
    mode: Literal["vector", "keyword", "hybrid"] = "hybrid"
    rerank: bool = True
    # Room for retrieved text in the prompt. The main cost lever (lesson 01).
    max_context_tokens: int = Field(default=1500, ge=100, le=20_000)
    # false: always compute a fresh answer (and don't store it).
    cache: bool = True


class CitationOut(BaseModel):
    n: int
    chunk_id: int
    source: str
    title: str
    heading: str


class UsageOut(BaseModel):
    input_tokens: int
    output_tokens: int


class AnswerResponse(BaseModel):
    answer: str
    refused: bool
    citations: list[CitationOut]
    invalid_citations: list[int]
    sources: list[str]  # the documents that were in the prompt, in order
    model: str
    usage: UsageOut
    cost_usd: float
    stop_reason: str
    cached: Literal["exact", "semantic"] | None = None


class UsageResponse(BaseModel):
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    answers: int
    exact_cache_hits: int
    semantic_cache_hits: int
    daily_budget_usd: float
    remaining_usd: float
