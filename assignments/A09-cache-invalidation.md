# Assignment 09: Precise Cache Invalidation

**Goal:** when a document changes, throw away only the cached answers that
could be wrong now, and keep the rest.

**Time:** about 1.5 hours (day 155, after lesson 09).
**Start from:** `git checkout -b a09 lesson-09`

## Why

Lesson 09 puts the collection version in the cache key. That's correct,
and it means fixing a typo in one runbook empties the cache for all 81
documents. In a wiki that's edited all day, the cache would almost never
hit. Precise invalidation keeps every answer that didn't depend on the
changed document.

Which answers *can* a change make wrong?

- An answer whose prompt **included** the changed or deleted document:
  that text has changed under it.
- A cached **refusal**, whenever content is added or changed: the new text
  might answer the question that couldn't be answered before.

An answer about the kettle, built from the kettle document alone, can't be
affected by a change to the plants document. (Strictly, a new document
could also *outrank* the sources a cached answer used. This assignment
accepts that risk; the TTL bounds it. Write down whether you'd accept it in
production.)

## The task

1. The answer cache key no longer includes the collection version: an
   answer stays cached across changes to the collection unless it's
   invalidated below.
2. When documents are added, updated or deleted in a collection (through
   `ingest_documents`, `delete_document`, and so the API endpoints that use
   them), delete from `answer_cache` in that collection:
   - every entry whose `sources` include a document that was **updated or
     deleted**;
   - every entry that is a **refusal**, when any document was **added or
     updated**.
3. Re-sending a document unchanged invalidates nothing.
4. Other collections are never affected.

`answer_cache.sources` (lesson 09's migration) already stores the
documents that were in each answer's prompt.

## Done when

```bash
pytest --assignment a09
pytest
```

## Hints

<details>
<summary>Hint 1: where to hook in</summary>

`ingest_documents` knows exactly what changed: its `IngestReport` has
`added`, `updated` and `deleted`. It already runs a transaction that bumps
the collection version when anything changed. Invalidate in the same
transaction, so the cache and the documents can't disagree.

</details>

<details>
<summary>Hint 2: arrays in Postgres</summary>

`sources && %s::text[]` is true when the two arrays share any element (the
overlap operator). psycopg turns a Python list into an array parameter.

</details>

<details>
<summary>Hint 3: the semantic cache</summary>

`get_semantic` filters on `collection_version` too. Once the key no longer
depends on the version, that filter would make the semantic cache miss
after every change. Should it go?

</details>

## Think about it

1. A new document outranks the source of a cached answer and would change
   it. How would you detect that without re-running every cached question?
2. Some caches invalidate by *time* only (every entry lives an hour). When
   is that good enough?
