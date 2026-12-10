"""The FastAPI application.

    uvicorn ragservice.main:app --reload

create_app() builds the app from Settings, so tests can build their own
with a test database and the fake LLM.
"""

import json
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Request

from ragservice import caching
from ragservice import ingest as ingest_lib
from ragservice.caching import CachedEmbedder
from ragservice.config import Settings
from ragservice.costs import BudgetExceeded, check_budget, log_answer, record_call, usage_today
from ragservice.answer import CostCapTooLow, answer_question
from ragservice.corpus import Document, load_corpus
from ragservice.db import Conn, create_pool
from ragservice.embeddings import make_embedder
from ragservice.grounding import check_grounding
from ragservice.llm import LLMError, RecordingLLM, make_llm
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
    UsageResponse,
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
        app.state.pool = pool = create_pool(settings.database_url)
        embedder = make_embedder(settings)
        use_cache = settings.embedding_cache
        if use_cache is None:  # by default only for remote embedders, where it pays
            use_cache = settings.embedder != "hashing"
        app.state.embedder = CachedEmbedder(embedder, pool) if use_cache else embedder

        def record(completion):
            # Its own connection and transaction: money spent is recorded
            # even if the request that spent it fails afterwards.
            with pool.connection() as c:
                record_call(c, "llm", completion)

        app.state.llm = RecordingLLM(make_llm(settings), record)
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
        _check_embedder(conn, body.collection, request.app.state.embedder)
        config = SearchConfig(
            mode=body.mode,
            k=body.k,
            rerank=body.rerank,
            fusion=body.fusion,  # assignment 05
            vector_weight=body.vector_weight,
            source_prefix=body.source_prefix,  # assignment 04
            tags=tuple(body.tags) if body.tags else None,
            include_superseded=body.include_superseded,  # boss
        )
        try:
            results = run_search(
                conn, request.app.state.embedder, body.query, config, body.collection, request.app.state.reranker
            )
        except LLMError as e:  # only with the LLM reranker
            raise HTTPException(503 if e.retryable else 502, str(e)) from e
        return SearchResponse(mode=body.mode, results=[SearchHit(**asdict(r)) for r in results])

    @app.post("/answer", response_model=AnswerResponse)
    def answer(body: AnswerRequest, conn: Conn, request: Request):
        state = request.app.state
        _check_embedder(conn, body.collection, state.embedder)
        config = SearchConfig(mode=body.mode, k=body.k, rerank=body.rerank, include_superseded=body.include_superseded)
        version = caching.collection_version(conn, body.collection)
        # Everything besides the question that decides the answer. Part of
        # the cache key, so changing any of it can't serve a stale answer.
        answer_settings = {
            "mode": body.mode, "k": body.k, "rerank": body.rerank,
            "max_context_tokens": body.max_context_tokens, "model": state.llm.model,
            "max_tokens": settings.answer_max_tokens,
            "include_superseded": body.include_superseded, "max_cost_usd": body.max_cost_usd,
        }
        settings_key = json.dumps(answer_settings, sort_keys=True)
        # Assignment 09: keys no longer include the collection version; the
        # ingest invalidates exactly the answers a change affects instead.
        key = caching.answer_key(body.collection, 0, body.question, answer_settings)
        question_vector = None

        if body.cache and version is not None:
            hit = caching.get_exact(conn, key, settings.answer_cache_ttl_seconds)
            cached = "exact" if hit else None
            if hit is None and settings.semantic_cache_threshold is not None:
                question_vector = state.embedder.embed([body.question], kind="query")[0]
                hit = caching.get_semantic(
                    conn, body.collection, version, settings_key, question_vector,
                    settings.semantic_cache_threshold, settings.answer_cache_ttl_seconds,
                )
                cached = "semantic" if hit else None
            if hit is not None:
                log_answer(conn, body.collection, body.question, cached, hit["refused"], 0.0)
                # A cached answer costs nothing now; its original usage is
                # kept for reference, but cost_usd reports this request.
                return {**hit, "cost_usd": 0.0, "cached": cached}

        def budget_guard(prompt, max_tokens):
            input_tokens = state.llm.count_tokens(prompt.system, prompt.messages)
            check_budget(conn, state.llm.model, input_tokens, max_tokens, settings.daily_budget_usd)

        try:
            a = answer_question(
                conn, state.embedder, state.llm, body.question, config, body.collection, state.reranker,
                body.max_context_tokens, settings.answer_max_tokens, before_llm=budget_guard,
                max_cost_usd=body.max_cost_usd,
            )
        except BudgetExceeded as e:
            raise HTTPException(429, str(e)) from e
        except CostCapTooLow as e:
            raise HTTPException(402, str(e)) from e
        except LLMError as e:
            # The provider failed after the SDK's own retries. 503 tells the
            # client to try again later; 502 that our upstream rejected the
            # request, which retrying won't fix.
            raise HTTPException(503 if e.retryable else 502, str(e)) from e
        response = _answer_response(a)
        log_answer(conn, body.collection, body.question, None, a.refused, a.cost_usd)
        # Only complete answers are cached: a truncated one (max_tokens)
        # would be served truncated forever.
        if body.cache and version is not None and a.stop_reason == "end_turn":
            if question_vector is None:
                question_vector = state.embedder.embed([body.question], kind="query")[0]
            caching.put(
                conn, key, body.collection, version, body.question, question_vector,
                {**response, "_settings": settings_key}, [s.source for s in a.sources], a.refused,
            )
        return response

    @app.get("/usage", response_model=UsageResponse)
    def usage(conn: Conn):
        report = usage_today(conn, settings.daily_budget_usd)
        return {**asdict(report), "remaining_usd": report.remaining_usd}

    return app


def _check_embedder(conn, collection: str, embedder) -> None:
    try:
        ingest_lib.check_embedder(conn, collection, embedder)
    except ingest_lib.IngestError as e:
        raise HTTPException(409, str(e)) from e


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
        "grounded": not check_grounding(a.text, [f"{x.heading} {x.content}" for x in a.sources]),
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
