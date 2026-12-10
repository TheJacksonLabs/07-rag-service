# Lesson 00: Start Here

> **Code for this lesson:** `git checkout lesson-00`
> Files: `corpus/`, `src/ragservice/corpus.py`, `tests/test_corpus.py`, `tests/conftest.py`, `compose.yaml`

You've built HTTP servers, a database-backed API, a ledger, a Redis clone,
an event-driven platform and a replicated key-value store. This repo is
about the thing everyone is bolting onto their products right now: asking
questions of your own documents with a large language model, and getting
answers you can trust.

The pattern is called **retrieval-augmented generation (RAG)**:

```
question ──► retrieve the few passages that matter ──► put them in the prompt ──► LLM answers, citing them
```

The model doesn't "know" Larkspur's expenses policy. It reads the passages
you retrieved, a few seconds before answering, the way you'd skim a wiki
page before replying to a colleague. That makes RAG mostly a **search
problem** wearing an AI costume. Which is good news for you: search is
engineering, and engineering can be measured.

## What you'll build

**ragservice**, a FastAPI service over Postgres:

- **ingest**: read documents, split them into chunks, turn each chunk into
  a vector (an *embedding*) and store it with pgvector;
- **search**: find the best chunks for a question, by meaning (vectors), by
  words (Postgres full-text search), and by both at once (hybrid search),
  optionally reranked;
- **answer**: build a prompt from the best chunks, ask the LLM, return an
  answer with citations, or refuse when the documents don't say;
- **eval**: a labelled question set and the metrics to know whether a change
  made retrieval and answers better or worse;
- **caching and cost control**: because every answer costs money.

## Why the fake LLM matters

There is no API key in this course. Everything runs **offline** against a
deterministic fake LLM and a local embedder you write yourself. That's not a
compromise:

- Tests must be deterministic. A test that calls a real model gets a
  slightly different answer every run, costs money, and fails when the
  network does.
- Swapping providers behind an interface is how real services are built:
  the fake in tests, Claude in production, a cheaper model for bulk jobs.
- The fake is honest. It answers only from the context you give it, so if
  your retrieval is bad, its answers are bad. You can't hide behind a clever
  model.

If you have an Anthropic account, set `ANTHROPIC_API_KEY` (or sign in once
with `ant auth login`) and the same code calls Claude. Lesson 01 shows how.
Nothing in the tests needs it.

## The corpus

`corpus/` holds 81 Markdown documents from Larkspur, a fictional payments
company: its handbook (leave, expenses, travel, security), engineering docs
(deploys, on-call, incidents), runbooks (one per alert), product docs (API
errors, pricing, payouts), postmortems and FAQs. Read
[corpus/README.md](../corpus/README.md) and open a few. You'll be asking
questions about them for two weeks, so it helps to know them a little.

They were written to be *realistic in the annoying ways*:

- The PTO and expenses policies exist in a **2025 version and a current
  one**, with different numbers. A search that finds the wrong one gives a
  confidently wrong answer.
- Eighteen runbooks share most of their vocabulary ("alert fires when...",
  "check the dashboard"). Telling them apart takes more than keywords.
- Some answers are one line inside a long page; some are in tables; some
  need an exact identifier like `ERR-5003`.

`src/ragservice/corpus.py` loads them:

```python
@dataclass(frozen=True)
class Document:
    source: str  # path relative to the corpus folder: the document's ID
    title: str
    text: str  # the body, without the front matter
    metadata: dict = field(default_factory=dict)
```

A document's **source** (`handbook/expenses.md`) is its ID everywhere:
in the database, in citations, in the eval sets. A path is stable,
readable and unique, which is everything you want from an ID a human will
see in an answer.

## What you need

- **Python 3.12 or newer.** `python3 --version`.
- **Docker**, for Postgres with the pgvector extension (from lesson 04).
- Nothing else. No GPU, no API key, no model downloads.

## Set up

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Same as repo 02: a virtualenv, an editable install, and `[dev]` for the
test tools. You should see the corpus tests pass.

Start Postgres now so it's ready when you need it:

```bash
docker compose up -d
docker compose ps        # "healthy" after a few seconds
```

It listens on **port 55433**, not the default 5432, so it can't collide
with repo 02's database if that's still running. The image is
`pgvector/pgvector:pg17`: plain Postgres 17 with the vector extension
compiled in.

## How the assignments work

Exactly as in repo 02. Assignment tests live in `tests/assignments/` and are
skipped in a normal `pytest` run. Start each assignment on its own branch
from the lesson's tag:

```bash
git checkout -b a01 lesson-01
pytest --assignment a01
```

Each assignment stands alone: assignment 05 never needs your solution to
assignment 03. Solutions are on the `solutions` branch. Try first.

Some assignment tests were tightened on `main` after the lesson tags were
made. When your tests pass, bring in the latest ones and run them again:

```bash
git checkout main -- tests/assignments
pytest --assignment a03
```

## The rhythm

This repo runs in parallel with the ops track (observability:
OpenTelemetry, Prometheus, Grafana), so plan on **1.5–2 hours a day** here.
The lessons are denser than in earlier repos, because most days combine a
lesson and its assignment:

| Days | What |
|---|---|
| 146 | Lessons 00 and 01, assignment 01 |
| 147–149 | Lessons 02–04 with their assignments |
| 150 | Solidify: rebuild the embedder and a chunker from a blank file |
| 151–155 | Lessons 05–09 with their assignments |
| 156–157 | The boss |

Read the lesson with the code open next to it. Run every "try it" command.
When a lesson shows numbers, run the command and compare with yours.

## Layout

```
corpus/           the documents you'll search
src/ragservice/   the service
tests/            tests; tests/assignments/ holds yours
eval/             eval question sets (from lesson 06)
lessons/          the course
assignments/      your tasks
```

Ready? [Lesson 01: how LLM APIs work](01-llm-apis.md).
