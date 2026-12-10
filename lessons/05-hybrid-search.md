# Lesson 05: Hybrid Search and Reranking

> **Code for this lesson:** `git checkout lesson-05`
> Files: `src/ragservice/migrations/0002_fulltext.sql`, `src/ragservice/search.py`, `src/ragservice/search_types.py`, `src/ragservice/fusion.py`, `src/ragservice/rerank.py`, `src/ragservice/schemas.py`, `src/ragservice/main.py`, `tests/test_hybrid.py`

Vector search finds text that *means* something similar. That's its
strength, and also its blind spot: an error code, a flag name, a ticket
number or a person's name has no "meaning" an embedding can capture. Ask
our vector search what `ERR-5003` means:

```
  vector:
     0.1722 runbooks/payments-api-5xx.md (3. Dependencies)
     0.1373 faq/glossary.md ()
     0.1254 postmortems/2026-03-webhook-backlog.md (Summary)
```

The right runbook, but the wrong section: "3. Dependencies" mentions
ERR-5003 in passing, and the section that *defines* it ("1. Which errors")
isn't in the top three. The product page listing error codes isn't either.
And the scores are low and close together: the embedding is mostly
guessing. Keyword search was invented for exactly this, decades before
embeddings. This lesson adds it, combines the two, and then reranks the
result.

## Full-text search in Postgres

Postgres has had serious full-text search since 2008. Two types:

- **`tsvector`**: a text reduced to normalised words (*lexemes*) with their
  positions. The `english` configuration drops stopwords and stems:

```sql
SELECT to_tsvector('english', 'Refunds are refunded; ERR-5003 means the ledger is unavailable');
-- 'refund':1,3 'err':4 '-5003':5 'mean':6 'ledger':8 'unavail':10
```

  Note `ERR-5003` became two lexemes, `err` and `-5003`: Postgres's parser
  reads "-5003" as a signed number. It still matches, because the query is
  parsed the same way. Tokenisation quirks like this are why you test
  search with your real identifiers.

- **`tsquery`**: a search condition over lexemes, with `&` (and), `|` (or),
  `!` (not) and `<->` (followed by).

`tsv @@ query` is true when the document matches. `ts_rank(tsv, query)`
scores how well.

### The column and the index

`src/ragservice/migrations/0002_fulltext.sql` adds the tsvector as a
**generated column**, so Postgres keeps it in sync with the content (no
trigger, no application code to forget), and indexes it with **GIN**:

```sql
ALTER TABLE chunks ADD COLUMN tsv tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', heading), 'A') || setweight(to_tsvector('english', content), 'B')
) STORED;

CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv);
```

GIN is an **inverted index**: lexeme → the rows containing it, like the
index at the back of a book. "Which chunks contain `chargeback`?" is one
lookup. `setweight` labels heading words `A` and body words `B`, and
`ts_rank` counts A-matches more: a section *titled* "Refunds" beats one
that mentions refunds once.

You already met this in repo 02's boss, searching task titles. The
difference here is the query.

### AND versus OR

`websearch_to_tsquery('english', 'how long are webhooks retried')` makes
`'long' & 'webhook' & 'retri'`: every word must be present. That's right
for a search box where people type keywords, and wrong for questions: one
word the chunk doesn't use ("long", "happens", "allowed") excludes the
best answer. So `keyword_search` ORs the query's lexemes together:

```sql
SELECT to_tsquery('simple', coalesce(string_agg(quote_literal(lexeme), ' | '), '')) AS query
FROM unnest(tsvector_to_array(to_tsvector('english', %(query)s))) AS lexeme
```

Read it inside out: normalise the question with the same `english`
configuration as the stored text; take its lexemes; quote each one with
`quote_literal` (so characters like `:` or `&` in user input can't change
the query's structure); join with `|`; parse with the `simple`
configuration, which doesn't re-stem words that are already stems. A
question of only stopwords becomes an empty query that matches nothing.

`test_query_syntax_in_user_input_is_harmless` throws `a:b & | ! ( ) '` at
it. Building a query language string from user input is the same class of
bug as SQL injection; quoting each piece is the parameterised-query
equivalent.

### What ts_rank doesn't do

Search engines rank with **BM25**, and it has two ideas `ts_rank` lacks:

- **IDF (inverse document frequency):** matching a rare word
  ("chargeback") is worth much more than matching a common one ("policy").
  `ts_rank` counts every lexeme the same.
- **Saturation:** the tenth occurrence of a word adds much less than the
  first.

So keyword search here is good at *finding* candidates (the GIN index makes
"any of these words" fast) and mediocre at *ordering* them. Look at a
question with a date in it:

```
How long did the payments outage on 14 January 2026 last?
  keyword:
     0.0232 handbook/pto-policy-2025.md ()
     0.0209 handbook/pto-policy.md ()
     0.0206 handbook/offboarding.md (Last day)
```

"January", "2026" and "last" are common words in this corpus, and without
IDF they outvote "outage". Vector search gets this one right. Each method
fails where the other works, which is the whole argument for using both.
(Extensions like ParadeDB's `pg_search` bring real BM25 to Postgres; the
reranker below brings it to our top candidates.)

## Hybrid search: reciprocal rank fusion

Run both searches, get two ranked lists, combine them. The problem: their
scores are on unrelated scales. A cosine similarity of 0.17 and a ts_rank
of 0.04 can't be added or compared. **Reciprocal rank fusion** (RRF)
ignores scores and uses only ranks (`src/ragservice/fusion.py`):

```python
for results in result_lists:
    for rank, r in enumerate(results, start=1):
        scores[r.chunk_id] = scores.get(r.chunk_id, 0.0) + 1.0 / (k + rank)
```

With `k = 60` (the value from the original paper, and a fine default):

| Chunk | Vector rank | Keyword rank | RRF score |
|---|---|---|---|
| A | 1 | — | 1/61 = 0.0164 |
| B | 3 | 2 | 1/63 + 1/62 = 0.0320 |
| C | — | 1 | 1/61 = 0.0164 |

B wins: being good in *both* lists beats being first in one. The `k`
damps the difference between the very top ranks, so agreement matters more
than any one retriever's favourite. RRF is popular because it's simple, has
one parameter that rarely needs tuning, and can't be thrown off by one
retriever's badly calibrated scores.

`search()` in `src/ragservice/search.py` runs each retriever for
`candidates = 30` results, fuses, and keeps `k`:

```python
elif config.mode == "hybrid":
    results = rrf(
        [
            vector_search(conn, embedder, query, config.candidates, collection),
            keyword_search(conn, query, config.candidates, collection),
        ],
        k=config.rrf_k,
    )
```

Every knob lives in a `SearchConfig` dataclass, because lesson 07 will
compare configurations side by side.

## Reranking

Retrieval has to scan the whole collection, so it uses cheap signals. A
**reranker** only looks at the 30 or so candidates retrieval returned, so
it can afford to be slow and careful, and reorders them. It can only
*reorder*: a chunk retrieval missed stays missed. Retrieval is for recall,
reranking is for precision.

In production the standard reranker is a **cross-encoder**: a model that
reads the query and one candidate *together* and outputs a relevance score.
Reading them together is what makes it better than comparing two separately
computed vectors. Hosted ones (Voyage, Cohere) are one API call for all
candidates.

`src/ragservice/rerank.py` has two rerankers behind one interface:

```python
class Reranker(Protocol):
    name: str

    def rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]: ...
```

**`LexicalReranker`** computes BM25 over the candidates, with IDF taken
from the candidate set itself, and title and heading terms counted twice.
Its final score blends BM25 with the candidate's retrieval position:

```python
prior = 1.0 - rank / n  # 1 for the first candidate, falling to ~0
scored.append((s / top + self.prior_weight * prior, rank, r))
```

Why keep the prior? The retrievers know things BM25 doesn't (the vectors
know "laptop" and "computer" are related). A reranker that throws away the
retrieval order entirely tends to make some queries much worse while
making others better.

**`LLMReranker`** asks the LLM to order the candidates and parses the list
of numbers it replies with. Note how defensive the parsing is: numbers that
aren't candidates are ignored, duplicates skipped, and candidates the model
leaves out keep their original order after the ones it ranked. Never trust
model output to be well formed. It costs one LLM call with every candidate
in the prompt, per search; it's there for when you have a key and want to
compare (`RAG_RERANKER=llm`).

On the three questions above, hybrid with lexical reranking:

```
What does ERR-5003 mean?
     1.5000 runbooks/payments-api-5xx.md (3. Dependencies)
     1.4024 product/error-codes.md (Server errors (5xx))
     1.1931 runbooks/payments-api-5xx.md (1. Which errors)
How long did the payments outage on 14 January 2026 last?
     1.4118 postmortems/2026-01-payments-outage.md ()
     1.3665 postmortems/2026-01-payments-outage.md (Summary)
     1.2466 postmortems/2026-01-payments-outage.md (Root causes)
```

The outage question, which plain hybrid got wrong (the PTO policies
outvoted the postmortem), is fixed by BM25's IDF. But three examples prove
nothing. Try `"how many vacation days do I get"` with `rerank: true` and
you'll find a query it makes *worse*. Is reranking better on balance? You
can't know from examples, which is exactly where lesson 06 starts.

## The API

`POST /search` gains `mode` (`vector`, `keyword` or `hybrid`, the new
default) and `rerank`:

```bash
curl -s localhost:8000/search -H 'content-type: application/json' \
  -d '{"query": "What does ERR-5003 mean?", "k": 3, "mode": "hybrid", "rerank": true}' | python -m json.tool
```

## Try it

```bash
python -m ragservice.migrate        # applies 0002_fulltext.sql
uvicorn ragservice.main:app --reload
```

1. Run the three questions above in all three modes, with and without
   rerank. Find one where hybrid beats both of its parts, and one where it
   loses to one of them.
2. In psql, look at a few tsvectors:
   `SELECT heading, tsv FROM chunks WHERE content LIKE '%acquirer-routing%';`
   How did `payments.acquirer-routing` get tokenised?
3. `EXPLAIN ANALYZE` a keyword query and find the GIN index (on 326 rows
   the planner may prefer a sequential scan; `SET enable_seqscan = off`
   shows the indexed plan).
4. Change `rrf_k` to 1 and to 1000 in a Python shell
   (`SearchConfig(rrf_k=1)`) and describe what happens to the fused order.

## Common mistakes

- **AND-ing every word of a question.** Fine for keyword boxes, wrong for
  natural-language questions.
- **Building tsquery strings from raw user input.** Quote each lexeme, or
  use the parsing functions; never concatenate.
- **Adding scores from different retrievers.** They're on different scales;
  use ranks (RRF) or normalise first (assignment 05).
- **Expecting a reranker to fix recall.** It reorders what retrieval found.
  Give it enough candidates (20–50) and a good first stage.
- **Trusting LLM output format.** Parse defensively and have a fallback.
- **Judging any of this from three examples.** Next lesson.

## Summary

- Vector search finds meaning; keyword search finds exact words,
  identifiers and names. Each fails where the other works.
- Postgres full-text search: `tsvector` (generated column), `tsquery`,
  `@@`, `ts_rank`, GIN index. OR the lexemes for questions; quote them.
- `ts_rank` has no IDF; BM25 does.
- Hybrid search fuses ranked lists; RRF uses ranks only, `1/(60 + rank)`.
- A reranker reorders the top candidates with a more expensive signal: a
  cross-encoder, an LLM, or here BM25 over the candidates. Keep the
  retrieval order as a prior.

**Assignment:** [A05: linear fusion](../assignments/A05-linear-fusion.md).
**Next:** [Lesson 06: building an eval set](06-eval-sets.md).
