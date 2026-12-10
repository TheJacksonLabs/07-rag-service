# Lesson 04: pgvector

> **Code for this lesson:** `git checkout lesson-04`
> Files: `src/ragservice/migrations/0001_documents.sql`, `src/ragservice/db.py`, `src/ragservice/ingest.py`, `src/ragservice/search.py`, `src/ragservice/main.py`, `src/ragservice/schemas.py`, `src/ragservice/vector_bench.py`, `src/ragservice/migrate.py`, `tests/conftest.py`, `tests/test_ingest.py`, `tests/test_search.py`, `tests/test_api.py`

The in-memory index from lesson 02 re-embeds the corpus every time the
program starts, forgets everything when it stops, and can't be shared by
two processes. Time for a database. Not a "vector database": the one you
already know, Postgres, with the **pgvector** extension.

## Why Postgres

There are dedicated vector databases, and at very large scale they earn
their place. For most services, the vectors belong next to the rest of
your data, for the same reasons everything else does:

- **One system to run**, back up, secure and monitor (the ops track will
  thank you).
- **Transactions.** A document and its chunks and vectors change together
  or not at all; no window where search returns chunks of a deleted page.
- **Filters and joins.** "Nearest chunks, but only runbooks, only documents
  this user may see, only updated this year" is a `WHERE` clause.
- **Everything from repo 02 still applies**: migrations, connection pools,
  `EXPLAIN`, indexes, constraints.

pgvector adds a `vector(n)` column type, distance operators, and two kinds
of index for nearest-neighbour search. Start the database if it isn't
running (`docker compose up -d`): the image `pgvector/pgvector:pg17` is
Postgres 17 with the extension built in.

## The schema

`src/ragservice/migrations/0001_documents.sql`, applied by the same
migration runner you built in repo 02:

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE collections (
    name        text PRIMARY KEY CHECK (name ~ '^[a-z0-9][a-z0-9_-]{0,62}$'),
    chunker     text NOT NULL,   -- e.g. markdown(max_tokens=300)
    embedder    text NOT NULL,   -- e.g. hashing-v1-512
    version     bigint NOT NULL DEFAULT 0,
    created_at  timestamptz NOT NULL DEFAULT now()
);
```

A **collection** is one searchable set of documents, chunked one way and
embedded by one model. Lesson 02 warned that vectors from different
embedders are incomparable, and lesson 03 that chunk IDs depend on the
chunker; the collection makes both explicit and enforced. Want to compare
fixed-size and markdown chunking? Ingest the same corpus into two
collections. (`version` goes up on every change; lesson 09 uses it.)

```sql
CREATE TABLE chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    collection   text NOT NULL,
    ordinal      int NOT NULL,
    heading      text NOT NULL DEFAULT '',
    content      text NOT NULL,
    token_count  int NOT NULL,
    embedding    vector(512) NOT NULL,
    UNIQUE (document_id, ordinal)
);
```

`vector(512)` is a typed column: inserting a 384-dimensional vector is an
error (`test_the_vector_column_rejects_the_wrong_dimension`), not silent
garbage. `ON DELETE CASCADE` means deleting a document deletes its chunks.
`collection` is copied onto each chunk so a search can filter without a
join.

### Getting vectors in and out

`src/ragservice/db.py` registers pgvector's adapter on every connection:

```python
def configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
```

After that, a numpy array passed as a query parameter becomes a `vector`
value, and a `vector` column comes back as a `pgvector.Vector` (call
`.to_numpy()` on it). No string formatting of 512 floats.

## Distance operators

| Operator | Distance | Use with |
|---|---|---|
| `<->` | Euclidean (L2) | models trained for L2 |
| `<=>` | cosine distance = 1 − cosine similarity | most text embeddings |
| `<#>` | negative inner product | unit vectors, when you want the dot product |

Our vectors are unit length, so all three would give the same ranking.
We use `<=>` because it's the conventional choice for text and its value is
easy to read: 0 is identical, 1 is unrelated.

## The ingest pipeline

`src/ragservice/ingest.py` turns documents into rows:

```
for each document:
    hash(title, text, metadata, chunker, embedder) == stored hash?  → skip
    chunk → embed in batches of 64 → in one transaction:
        upsert the document row, delete its old chunks, insert the new ones
bump the collection's version if anything changed
```

Three properties to notice:

**Idempotent.** Run it twice and the second run does nothing:

```bash
python -m ragservice.migrate
python -m ragservice.ingest
python -m ragservice.ingest
```

```
default: 81 added, 0 updated, 0 unchanged, 0 deleted; 326 chunks written
default: 0 added, 0 updated, 81 unchanged, 0 deleted; 0 chunks written
```

With a paid embedding API, re-embedding an unchanged corpus every night is
money for nothing. The hash includes the chunker and embedder names, so
changing either *does* re-process everything, as it must.

**Atomic per document.** Old chunks are deleted and new ones inserted in
one transaction. A concurrent search sees the old version or the new one,
never neither. Deleting and re-inserting all of a document's chunks is
simpler than diffing them, and the transaction makes it invisible.

**Prune is explicit.** `prune=True` (used by the CLI and `POST /ingest`)
deletes documents that are no longer in the corpus folder. Adding a single
document through `POST /documents` doesn't prune, or it would delete
everything else.

`ensure_collection` refuses to ingest into a collection with a different
chunker or embedder (HTTP 409 from the API). One more mistake made
impossible instead of merely unlikely.

## Vector search in SQL

`src/ragservice/search.py`:

```sql
SELECT c.id AS chunk_id, d.source, d.title, c.heading, c.content,
       1 - (c.embedding <=> %(q)s) AS score
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE c.collection = %(collection)s
ORDER BY c.embedding <=> %(q)s
LIMIT %(k)s
```

`ORDER BY distance LIMIT k` is the shape a vector index can answer. Note
what's *not* there: a tie-breaker like `, c.id`. The index can only produce
rows in distance order; a second sort key would make the planner compute
every distance and sort instead.

## Indexes: exact versus approximate

Without an index, Postgres computes the distance to every row and keeps the
k smallest: **exact** search, the same as lesson 02's matrix product. That's
what you get on our 326 chunks even though there's an index:

```sql
EXPLAIN ANALYZE SELECT id FROM chunks WHERE collection = 'default'
ORDER BY embedding <=> '[...]' LIMIT 5;
```

```
Limit  (actual time=0.846..0.847 rows=5 loops=1)
  ->  Sort  (actual time=0.845..0.845 rows=5 loops=1)
        Sort Method: top-N heapsort  Memory: 25kB
        ->  Seq Scan on chunks c  (actual time=0.035..0.805 rows=326 loops=1)
Execution Time: 0.866 ms
```

The planner is right: scanning 326 rows takes under a millisecond. Indexes
matter at scale, and vector indexes are different from the B-trees you
know: they're **approximate**. They trade a little recall for a lot of
speed. pgvector has two:

- **HNSW** (hierarchical navigable small world): a layered graph where each
  vector links to its near neighbours. A search starts at the top layer and
  greedily walks towards the query, keeping the `ef_search` best candidates
  seen. Fast, good recall, slow-ish to build, more memory. The default
  choice; it's what the migration creates.
- **IVFFlat**: clusters the vectors into lists and searches only the
  nearest few lists. Faster to build, smaller, needs data present before
  you build it, and usually lower recall for the same speed.

See the trade-off for yourself:

```bash
python -m ragservice.vector_bench --rows 20000
```

```
loaded 20000 vectors in 0.2 s
built the HNSW index in 9.2 s

method                 median ms  recall@10
exact (no index)           36.35      1.000
hnsw ef_search=10           0.60      0.724
hnsw ef_search=40           0.93      0.966
hnsw ef_search=100          1.52      1.000
hnsw ef_search=200          2.43      1.000
```

(Numbers from a small cloud VM; yours will differ, the shape won't.)
**Recall@10** is the share of the true ten nearest neighbours the index
found. The default `ef_search=40` is 40 times faster than exact and misses
about one neighbour in thirty. Raising `ef_search` buys recall with
latency, per query, with `SET hnsw.ef_search = 100`. Exact search grows
linearly with the table; at a million chunks it would take about two
seconds per query, HNSW a few milliseconds.

Two traps the benchmark ran into while it was being written:

- The data had to be *shaped like embeddings* (see `points()`). Uniformly
  random 512-dimensional vectors are the worst case for every approximate
  index: all points are nearly equidistant, so "nearest" barely means
  anything.
- psycopg **prepares** a query it sees repeatedly, and Postgres reuses the
  prepared plan. The first run disabled index scans, so every later run
  silently reused the no-index plan and looked exactly as slow. Hence
  `prepare=False` in the benchmark. Remember this the day a setting you
  changed "does nothing".

### Filters and approximate indexes

Approximate indexes and `WHERE` clauses interact badly. HNSW finds the
`ef_search` nearest candidates, and *then* the filter throws out the ones
that don't match. Filter for something rare and you can get 2 results when
you asked for 10, even though plenty of matching rows exist. For years this
was pgvector's biggest gotcha. Version 0.8 added **iterative index scans**:
if too few rows survive the filter, keep walking the graph. The pgvector in
our image (1.0) has them on by default (`hnsw.iterative_scan =
strict_order`); on older versions, set it yourself. Assignment 04 builds
filters on top of this.

## The API

`src/ragservice/main.py` follows repo 02's structure: `create_app(settings)`
builds the pool, the embedder and the LLM once, in the lifespan, and
routes take a connection from the pool per request.

| Method | Path | What |
|---|---|---|
| `POST` | `/ingest` | re-sync a collection with the server's corpus folder |
| `POST` | `/documents` | add or replace one document |
| `GET` | `/documents?collection=` | list documents with chunk counts |
| `DELETE` | `/documents/{source}` | delete a document and its chunks |
| `POST` | `/search` | `{"query": ..., "k": 5, "collection": "default"}` |

Notice that `POST /ingest` takes no path: the corpus folder is
configuration (`RAG_CORPUS_DIR`). An endpoint that reads whatever path a
client names is a file-disclosure bug. And `SearchRequest` forbids unknown
fields: a typo like `"colection"` is a 422, not a silent search of the
default collection.

### Tests against the real thing

`tests/conftest.py` creates a fresh `ragservice_test` database per run (as
in repo 02) and ingests the corpus **once per session** into `default`:
326 chunks take about a second, and doing it per test would make the suite
crawl. The price is a rule: tests treat `default` as read-only. Tests that
write get their own collection from the `collection` fixture, which deletes
it afterwards.

## Try it

```bash
python -m ragservice.migrate && python -m ragservice.ingest
uvicorn ragservice.main:app --reload
```

```bash
curl -s localhost:8000/search -H 'content-type: application/json' \
  -d '{"query": "the ledger read replica is lagging behind", "k": 3}' | python -m json.tool
```

Then:

1. Ingest a second collection with fixed-size chunks and search it:
   `python -m ragservice.ingest --collection fixed200 --chunker fixed --max-tokens 200`,
   then add `"collection": "fixed200"` to the search body.
2. Try ingesting into `fixed200` with `--chunker markdown`. Read the error.
3. Edit one corpus file, re-run the ingest, and check the report says
   `1 updated`. Undo the edit and run it again.
4. In psql (`docker compose exec db psql -U postgres ragservice`), run the
   `EXPLAIN ANALYZE` above, then `SET enable_seqscan = off;` and run it
   again to see the HNSW index scan.
5. Run the benchmark with `--rows 100000` and watch exact search grow
   while HNSW barely moves.

## Common mistakes

- **Mixing embedders in one table.** Nothing errors; results are nonsense.
  Record the embedder with the vectors and enforce it.
- **Re-embedding everything on every ingest.** Hash what went into the
  vectors and skip unchanged documents.
- **Assuming the vector index is exact.** It's approximate: measure recall
  and tune `ef_search`.
- **Filtering after an approximate search without iterative scans**, and
  getting fewer results than asked for.
- **Adding a secondary sort key** to a vector `ORDER BY`, which stops the
  index from being used.
- **Benchmarking with uniform random vectors**, or with a prepared plan you
  forgot about.

## Summary

- pgvector puts vectors in Postgres: a typed `vector(n)` column, distance
  operators, and approximate indexes, next to the rest of your data.
- A collection pins one chunker and one embedder; ingest is idempotent
  (content hash) and atomic per document.
- Vector search is `ORDER BY embedding <=> q LIMIT k`.
- Exact search is linear in the table; HNSW is approximate, much faster,
  and tunable with `ef_search`. Measure recall, don't assume it.
- Filters and approximate indexes need iterative scans to return k rows.

**Assignment:** [A04: filtered search](../assignments/A04-filtered-search.md).
**Next:** [Lesson 05: hybrid search and reranking](05-hybrid-search.md).
