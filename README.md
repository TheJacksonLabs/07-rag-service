# 07 · RAG Service

A **retrieval-augmented question-answering service** in Python, FastAPI and
PostgreSQL with pgvector. You give it a pile of documents; it answers
questions about them, cites its sources, refuses when the documents don't
say, and tells you what every answer cost. Built as a course, where every
step has a lesson explaining it and an assignment where you build part of it
yourself.

The documents are the internal wiki of **Larkspur**, a payments company that
doesn't exist: 81 handbook pages, engineering docs, runbooks, product docs
and postmortems, written so every answer is checkable. And because "it seems
to work" is not a measurement, the course builds an **evaluation harness**
early and uses it to prove each improvement with numbers.

Everything runs offline. Without an API key the service uses a deterministic
fake LLM and a local embedder, so every test and every lesson works on a
plane. With `ANTHROPIC_API_KEY` set, the same code calls Claude.

Part of the [200-day engineering roadmap](../00-engineering-roadmap).
**Days 146–157.**

## Lessons

| # | Lesson | You learn | Assignment |
|---|--------|-----------|------------|
| 00 | [Start here](lessons/00-start-here.md) | Setup, the corpus, how the repo works | — |
| 01 | [How LLM APIs work](lessons/01-llm-apis.md) | Messages, tokens, context windows, cost, streaming, a provider interface and a fake | [A01: a cost meter](assignments/A01-cost-meter.md) |
| 02 | [Embeddings](lessons/02-embeddings.md) | Vectors, cosine similarity, a local hashing embedder, brute-force search | [A02: diverse results with MMR](assignments/A02-mmr.md) |
| 03 | [Chunking strategies](lessons/03-chunking.md) | Fixed-size, overlap and structure-aware chunks, and what chunk size trades | [A03: sentence chunks](assignments/A03-sentence-chunks.md) |
| 04 | [pgvector](lessons/04-pgvector.md) | Vector columns, distance operators, HNSW, an idempotent ingest pipeline, the search API | [A04: filtered search](assignments/A04-filtered-search.md) |
| 05 | [Hybrid search and reranking](lessons/05-hybrid-search.md) | Postgres full-text search, reciprocal rank fusion, reranking | [A05: linear fusion](assignments/A05-linear-fusion.md) |
| 06 | [Building an eval set](lessons/06-eval-sets.md) | Question types, evidence labels, leakage, held-out sets, recall, MRR, nDCG | [A06: write your own eval questions](assignments/A06-eval-questions.md) |
| 07 | [Measuring and improving retrieval](lessons/07-measuring-retrieval.md) | An eval runner, comparing configurations, reading failures | [A07: is it really better?](assignments/A07-sign-test.md) |
| 08 | [Answering with citations](lessons/08-answering.md) | Prompt assembly, token budgets, citations, refusing, faithfulness | [A08: a grounding checker](assignments/A08-grounding-check.md) |
| 09 | [Caching and cost control](lessons/09-caching-and-cost.md) | Embedding, answer and semantic caches, a cost ledger, budgets | [A09: precise cache invalidation](assignments/A09-cache-invalidation.md) |
| — | | | [Boss: production answers](assignments/BOSS-production-answers.md) |

Each lesson ends at a git tag: `git checkout lesson-04`.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
docker compose up -d          # Postgres + pgvector on localhost:55433 (from lesson 04)
pytest
python -m ragservice.migrate && python -m ragservice.ingest
uvicorn ragservice.main:app --reload    # then open http://localhost:8000/docs
```

## Assignments

```bash
git checkout -b a03 lesson-03
pytest --assignment a03
```

Reference solutions live on the `solutions` branch.
