# Assignment 04: Filtered Search

**Goal:** let callers restrict a search to part of the corpus: documents
under a path, and documents with given tags.

**Time:** about 1.5 hours (day 149, after lesson 04).
**Start from:** `git checkout -b a04 lesson-04`

## Why

The on-call engineer at 03:00 wants runbooks, not the parental leave
policy. A product docs widget should only ever search `product/`. And in a
real deployment, filters are how you enforce **permissions**: an employee
must never retrieve a document they're not allowed to read, so the filter
belongs in the query, not in a post-processing step that might be skipped.

## The task

### 1. `vector_search` filters

In `src/ragservice/search.py`, add two optional keyword parameters:

```python
def vector_search(conn, embedder, query, k=5, collection="default",
                  source_prefix: str | None = None, tags: list[str] | None = None) -> list[SearchResult]:
```

- `source_prefix`: only chunks of documents whose `source` **starts with**
  this string. It's a literal prefix: `%` and `_` have no special meaning
  (`"run_ooks/"` matches nothing).
- `tags`: only documents whose front matter `tags` include **every** given
  tag (stored in `documents.metadata`, see lesson 04's schema). `None` or
  `[]` means no tag filter.
- Both filters combine with AND.
- Results are the best `k` *matching* chunks, in the same order as an
  unfiltered search would rank them. If at least `k` chunks match, you get
  exactly `k`.
- With no filters, results are exactly what they were before.

### 2. The API

`POST /search` accepts the same two fields:

- `source_prefix`: optional string, 1 to 200 characters.
- `tags`: optional list of at most 10 strings, each 1 to 50 characters.

Anything else is a 422.

## Done when

```bash
pytest --assignment a04
pytest
```

## Hints

<details>
<summary>Hint 1: a literal prefix</summary>

`LIKE 'runbooks/%'` works until someone's prefix contains `%` or `_`.
Postgres has a function that tests "starts with" with no pattern
language at all. Find it.

</details>

<details>
<summary>Hint 2: tags in jsonb</summary>

`metadata` is `jsonb` like `{"tags": ["runbook", "ledger"], ...}`. The
containment operator `@>` answers "does the left side contain the right
side": `metadata @> '{"tags": ["runbook", "databases"]}'`. Build the right
side with `json.dumps` and pass it as a parameter.

</details>

<details>
<summary>Hint 3: optional filters in one query</summary>

`AND (%(prefix)s::text IS NULL OR starts_with(d.source, %(prefix)s))` keeps
one SQL statement for every combination. The `::text` cast tells Postgres
the parameter's type even when it's NULL.

</details>

## Think about it

1. Run `EXPLAIN ANALYZE` on a filtered search on the 326-chunk corpus.
   Is the HNSW index used? Why not, and when would it be?
2. If the filter were "documents this user may read", and a user could read
   only 0.1% of a million chunks, what would iterative scanning cost? What
   other index could help?
3. Should `source_prefix` filter documents or chunks? What changes if
   chunks could come from attachments of a document?
