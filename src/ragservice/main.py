"""The FastAPI application.

    uvicorn ragservice.main:app --reload

create_app() builds the app from Settings, so tests can build their own
with a test database and the fake LLM.
"""

from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Request

from ragservice import ingest as ingest_lib
from ragservice.config import Settings
from ragservice.answer import answer_question
from ragservice.corpus import Document, load_corpus
from ragservice.db import Conn, create_pool
from ragservice.embeddings import make_embedder
from ragservice.llm import make_llm
from ragservice.schemas import (
    AnswerRequest,
    AnswerResponse,
    DocumentIn,
    DocumentOut,
    DocumentWritten,
    IngestRequest,
    IngestResponse,
    SearchHit,
    SearchRequest,
    SearchResponse,
)
from ragservice.rerank import make_reranker
from ragservice.search import SearchConfig, search as run_search


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Built once at startup and shared by every request: the pool, the
        # embedder and the LLM provider.
        app.state.settings = settings
        app.state.pool = create_pool(settings.database_url)
        app.state.embedder = make_embedder(settings)
        app.state.llm = make_llm(settings)
        app.state.reranker = make_reranker(settings.reranker, app.state.llm)
        try:
            yield
        finally:
            app.state.pool.close()

    app = FastAPI(title="ragservice", lifespan=lifespan)

    @app.get("/health")
    def health(conn: Conn):
        conn.execute("SELECT 1")
        return {"status": "ok"}

    @app.post("/ingest", response_model=IngestResponse)
    def ingest(body: IngestRequest, conn: Conn, request: Request):
        """Re-sync a collection with the corpus folder on the server.

        The folder is configuration (RAG_CORPUS_DIR), never a request
        parameter: an API that reads any path a client names is a file
        disclosure bug waiting to happen."""
        docs = load_corpus(settings.corpus_dir)
        try:
            report = ingest_lib.ingest_documents(
                conn, docs, request.app.state.embedder, body.collection, body.chunker, body.max_tokens, prune=True
            )
        except ingest_lib.IngestError as e:
            raise HTTPException(409, str(e)) from e
        return IngestResponse(collection=body.collection, **asdict(report))

    @app.post("/documents", response_model=DocumentWritten, status_code=201)
    def put_document(body: DocumentIn, conn: Conn, request: Request):
        """Add or replace one document."""
        doc = Document(body.source, body.title, body.text.strip() + "\n", dict(body.metadata))
        try:
            report = ingest_lib.ingest_documents(
                conn, [doc], request.app.state.embedder, body.collection, body.chunker, body.max_tokens
            )
        except ingest_lib.IngestError as e:
            raise HTTPException(409, str(e)) from e
        return _document(conn, body.collection, body.source) | {"changed": report.changed}

    @app.get("/documents", response_model=list[DocumentOut])
    def list_documents(conn: Conn, collection: str = "default"):
        rows = conn.execute(
            """
            SELECT d.source, d.title, d.metadata, count(c.id) AS chunks
            FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
            WHERE d.collection = %s
            GROUP BY d.id ORDER BY d.source
            """,
            (collection,),
        ).fetchall()
        return rows

    @app.delete("/documents/{source:path}", status_code=204)
    def delete_document(source: str, conn: Conn, collection: str = "default"):
        if not ingest_lib.delete_document(conn, collection, source):
            raise HTTPException(404, "no such document")

    @app.post("/search", response_model=SearchResponse)
    def search(body: SearchRequest, conn: Conn, request: Request):
        config = SearchConfig(mode=body.mode, k=body.k, rerank=body.rerank)
        results = run_search(
            conn, request.app.state.embedder, body.query, config, body.collection, request.app.state.reranker
        )
        return SearchResponse(mode=body.mode, results=[SearchHit(**asdict(r)) for r in results])

    @app.post("/answer", response_model=AnswerResponse)
    def answer(body: AnswerRequest, conn: Conn, request: Request):
        state = request.app.state
        config = SearchConfig(mode=body.mode, k=body.k, rerank=body.rerank)
        a = answer_question(
            conn, state.embedder, state.llm, body.question, config, body.collection, state.reranker,
            body.max_context_tokens,
        )
        return _answer_response(a)

    return app


def _answer_response(a) -> dict:
    return {
        "answer": a.text,
        "refused": a.refused,
        "citations": [asdict(c) for c in a.citations],
        "invalid_citations": list(a.invalid_citations),
        "sources": [s.source for s in a.sources],
        "model": a.model,
        "usage": {"input_tokens": a.usage.input_tokens, "output_tokens": a.usage.output_tokens},
        "cost_usd": a.cost_usd,
        "stop_reason": a.stop_reason,
    }


def _document(conn, collection: str, source: str) -> dict:
    row = conn.execute(
        """
        SELECT d.source, d.title, d.metadata, count(c.id) AS chunks
        FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
        WHERE d.collection = %s AND d.source = %s GROUP BY d.id
        """,
        (collection, source),
    ).fetchone()
    return dict(row)


app = create_app()
