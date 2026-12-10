# Lesson 09: Caching and Cost Control

> **Code for this lesson:** `git checkout lesson-09`
> Files: `src/ragservice/migrations/0003_caching.sql`, `src/ragservice/caching.py`, `src/ragservice/costs.py`, `src/ragservice/main.py` (`/answer`, `/usage`), `src/ragservice/answer.py` (`before_llm`), `src/ragservice/llm/__init__.py` (`RecordingLLM`), `src/ragservice/config.py`, `tests/test_caching.py`, `tests/conftest.py`

Every answer costs money, every day, forever. Lesson 01 put a price on
one request; this lesson makes the service keep the bill: avoid paying
twice for the same work, record what was spent, and refuse to overspend.

## Where the money goes

One answer from lesson 08, priced at Opus rates:

| Part | Tokens | Cost |
|---|---|---|
| system prompt | ~146 | $0.00058 |
| five retrieved chunks | ~450 | $0.00180 |
| question and wrapping | ~20 | $0.00008 |
| answer (output) | ~15–40 | $0.00030–0.00080 |
| **total** | | **~$0.003** |

A thousand employees asking ten questions a day is $30 a day, $11,000 a
year, before anyone asks a long question. The levers, roughly in the order
you should reach for them:

1. **Send less.** The retrieved context is most of the input. Lessons 03,
   07 and 08 measured it: whole documents cost twice as much for the same
   correctness. `max_context_tokens` is a dial; turn it with the eval
   running.
2. **Use a cheaper model where it's good enough.** Haiku is forty times
   cheaper than Opus per token. Whether it answers your questions as well
   is an eval question (`RAG_LLM_MODEL=claude-haiku-5-5`, then
   `python -m ragservice.evals answers`), not a guess.
3. **Don't do the same work twice.** Caching, below.
4. **Know what you spent, and stop before you overspend.** The ledger and
   the budget, below.

## Three caches

`src/ragservice/caching.py`, from safest to riskiest.

### 1. Embeddings

The same text embedded by the same model always gives the same vector.
So a cache keyed by `(embedder, kind, sha256(text))` can never be stale
and never be wrong:

```python
class CachedEmbedder:
    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray:
        hashes = [text_hash(t) for t in texts]
        ... SELECT the cached ones, embed only the rest, INSERT them ...
```

It *is* an `Embedder` with the same name as the one it wraps (the
vectors are identical), so nothing else changes. Now measure before you
switch it on, on the 326 corpus chunks:

| | time |
|---|---|
| hashing embedder, 326 chunks in one batch | 113 ms |
| cache, cold (embeds and stores) | 131 ms |
| cache, warm, one batch | 26 ms |
| hashing embedder, 50 single queries | 16 ms |
| cache, warm, 50 single lookups | 28 ms |

For our local embedder, a cached *query* lookup (a database round trip) is
slower than just computing it. A remote embedding API is different: tens to
hundreds of milliseconds and a bill per call. So `Settings.embedding_cache`
defaults to "on for remote embedders only". A cache is an optimisation,
and optimisations get measured.

### 2. Exact answers

The same question about the same documents with the same settings gets the
same answer. The hard part is the word *same*. `answer_key` hashes
everything an answer depends on:

```python
payload = json.dumps(
    {"c": collection, "v": version, "q": normalize_question(question), "s": settings}, sort_keys=True
)
```

- the **question**, normalised, so `How long...?` and `how long ...`
  share an entry;
- the **collection and its version**: the version (lesson 04's
  `collections.version`) goes up on every ingest change, so a changed
  document means new keys, and stale answers are never served;
- every **setting** that changes retrieval or generation: mode, k, rerank,
  context budget, model, max tokens.

Forget a setting and the cache serves answers made under other rules; the
test `test_different_settings_are_different_entries` is there for that.
`sort_keys=True` matters too: two dicts with the same content must
serialise identically, or "the same" key differs by key order.

Two rules about what goes in:

- **Only complete answers.** One cut off by `max_tokens` would be served
  truncated until it expires.
- **Entries expire** (`answer_cache_ttl_seconds`, a day by default). Even
  with correct invalidation, an expiry bounds the damage of a bug in it.

Invalidating by collection version is correct but blunt: editing one
document throws away every cached answer in the collection, including
those about unrelated documents. Assignment 09 makes it precise.

### 3. Similar questions: the semantic cache

People rarely ask the *exact* same question. A semantic cache embeds the
question and reuses the answer to a cached question whose embedding is
close enough (`get_semantic`: nearest cached question in the same
collection version and settings, if its similarity is above a threshold).
Many more hits. Now look at what "close enough" means with our embedder:

| Question pair | Similarity | Same answer? |
|---|---|---|
| How long are idempotency keys remembered? / ...kept? | 0.789 | yes |
| When do carried-over PTO days expire? / When do carried over PTO days expire | 0.772 | yes |
| How many PTO days do I get? / How many PTO days can I carry over? | **0.828** | **no** |
| What is the meal limit per day on a business trip? / What's the daily meal limit when travelling for work? | 0.451 | yes |

The pair that needs *different* answers is more similar than the
paraphrases that need the same one. No threshold separates them: set it
low enough to catch the paraphrases, and "how many can I carry over" gets
"27 days". `test_semantic_cache_can_serve_the_wrong_answer` demonstrates
exactly that. A better embedding model narrows the problem; it doesn't
remove it, because questions that differ in one word ("carry over",
"not", "London" versus "Zurich") are *supposed* to be close in meaning.

So the semantic cache is **off** by default
(`RAG_SEMANTIC_CACHE_THRESHOLD` unset). Turn it on only for traffic where
near-duplicates really are duplicates (a FAQ widget with suggested
questions), and only after measuring its false-hit rate on labelled pairs.

### What about the provider's prompt cache?

Claude can cache a request's *prefix* (tools, system prompt, early
messages): later requests starting with the same bytes pay about a tenth of
the input price, or less, for the cached part. It's the right tool when
many requests share a long, stable beginning: a big system prompt, a long
document asked about repeatedly, a multi-turn conversation. For us it
does nothing: the only stable prefix is a 146-token system prompt, and
there's a minimum prefix length (512 tokens on current models) below which
requests silently aren't cached. The retrieved sources differ per question,
so they can't be cached. If you build a chat on top of this service, or
grow the system prompt, revisit it, and verify with
`usage.cache_read_input_tokens` that it actually hits.

## The ledger

Every LLM call that costs money is recorded in `llm_calls`
(`src/ragservice/costs.py`): model, tokens of each kind, cost. The app
wraps its provider in a `RecordingLLM`, so every call is recorded, the
reranker's included, and nothing can forget to:

```python
def record(completion):
    # Its own connection and transaction: money spent is recorded
    # even if the request that spent it fails afterwards.
    with pool.connection() as c:
        record_call(c, "llm", completion)

app.state.llm = RecordingLLM(make_llm(settings), record)
```

Read that comment twice. If the request's own transaction recorded the
cost and the request then failed, the rollback would erase a cost that the
provider will still bill you for.

Every answer served, from the cache or not, goes into `answer_log`.
`GET /usage` reports today:

```json
{"llm_calls": 1, "input_tokens": 712, "output_tokens": 13, "cost_usd": 0.003108,
 "answers": 2, "exact_cache_hits": 1, "semantic_cache_hits": 0,
 "daily_budget_usd": 5.0, "remaining_usd": 4.996892}
```

## The budget

`RAG_DAILY_BUDGET_USD` (5 dollars by default) caps a day's LLM spending.
The check is assignment 01's idea, moved to the database: before the LLM
call, the **worst case** of this request (every input token, plus
`max_tokens` of output) must fit in what's left. `answer_question` grew a
hook for exactly that moment, when the prompt is known but nothing has been
spent:

```python
def budget_guard(prompt, max_tokens):
    input_tokens = state.llm.count_tokens(prompt.system, prompt.messages)
    check_budget(conn, state.llm.model, input_tokens, max_tokens, settings.daily_budget_usd)
```

Over budget is `429 Too Many Requests` with a message saying so. Cached
answers cost nothing and are served regardless: when the budget runs out,
the service degrades to "answers it already knows" instead of falling over.

Notice `answer_max_tokens` (512) in the settings. Output is the expensive
kind of token and the worst case is computed from `max_tokens`, so a
generous limit makes every budget check pessimistic. Short answers need a
short limit.

The known gap, written in `costs.py`: two requests checked at the same
moment can both pass and together overspend by up to one request's worst
case. For a daily budget that's fine. For a hard limit, reserve the worst
case in the ledger inside a locked transaction, and settle it afterwards.

## Tests and the cache

The cache is shared state, so tests could pass or fail depending on what an
earlier test cached. `tests/conftest.py`'s `make_client` fixture empties
the caches and the ledger before each client is built, and
`make_client(daily_budget_usd=0)` builds one with changed settings.

## Try it

```bash
python -m ragservice.migrate        # applies 0003_caching.sql
uvicorn ragservice.main:app --reload
```

```bash
ask() { curl -s localhost:8000/answer -H 'content-type: application/json' -d "{\"question\": \"$1\"}" \
  | python -c 'import json,sys; r=json.load(sys.stdin); print(r["cached"], r["cost_usd"], r["answer"])'; }
ask "How long are idempotency keys remembered?"
ask "how long are idempotency keys remembered"
curl -s localhost:8000/usage | python -m json.tool
```

Then:

1. Edit `corpus/product/api-rate-limits.md` (change 24 hours to 48),
   re-ingest, and ask again. Was the cache invalidated? Which other cached
   answers were thrown away with it? (Assignment 09.)
2. Restart with `RAG_SEMANTIC_CACHE_THRESHOLD=0.75` and reproduce the PTO
   false hit.
3. Restart with `RAG_DAILY_BUDGET_USD=0.02` and ask new questions until you
   get a 429. Then ask an old one.
4. Work out how many questions a day $5 buys at 1,500 and at 400 context
   tokens, on Opus and on Haiku.

## Common mistakes

- **A cache key missing something the answer depends on.** The cache then
  serves answers made under other settings or older documents.
- **Caching without invalidation**, or with only a TTL, so answers go stale
  when documents change.
- **Semantic caching by default.** Similar questions can need different
  answers; measure the false-hit rate first.
- **Recording spend inside the request's transaction**, where a rollback
  erases it.
- **Checking the budget after the call.** By then the money is spent.
- **Caching truncated or failed answers.**
- **Caching what's cheaper to recompute.** Measure.

## Summary

- RAG cost is mostly input: retrieve less, pick the cheapest model the eval
  accepts, and don't pay twice for the same work.
- Embedding cache: always correct; worth it for remote embedders.
- Exact answer cache: key on everything the answer depends on, including
  the collection version; invalidate on change; expire anyway.
- Semantic cache: more hits and wrong answers; off unless measured.
- Record every call in a ledger outside the request transaction; check the
  worst case against the budget before calling; serve cached answers when
  the budget is gone.

**Assignment:** [A09: precise cache invalidation](../assignments/A09-cache-invalidation.md).
**Then:** [the boss](../assignments/BOSS-production-answers.md).
