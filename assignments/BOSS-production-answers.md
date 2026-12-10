# Boss Assignment: Production Answers

**Goal:** make the service's answers trustworthy and affordable enough to
ship: never quote an outdated policy, never exceed a per-request cost cap,
and prove it on a held-out question set, end to end through the API.

**Time:** 2 days (days 156–157). **Start from:** `git checkout -b boss main`

(`main` is lesson 09 plus fixes made after a review, including stricter
boss tests. Starting from the `lesson-09` tag gives you older tests that a
wrong solution can pass.)

No hints this time. Everything you need is in lessons 01–09. The tests in
`tests/assignments/test_boss.py` talk to the service only over HTTP, like
a real client.

---

## Part A: superseded documents

Two Larkspur policies exist in two versions. The 2025 ones carry
`superseded_by` in their front matter, and the service happily retrieves
them: lesson 08's failures (dev-02, dev-03, dev-05) were all an old policy
quoted with confidence.

### Requirements

1. A document whose metadata has a `superseded_by` key is **never
   retrieved by default**: not by vector, keyword or hybrid search, with
   or without reranking, through `/search` or `/answer`.
2. `POST /search` and `POST /answer` accept `include_superseded` (boolean,
   default `false`). With `true`, superseded documents are searchable
   again (someone asking "what was the 2025 meal limit?" deserves an
   answer).
3. This applies to documents added through `POST /documents` with
   `"metadata": {"superseded_by": "..."}` as well as to the corpus.
4. Filter in the database, in the retrieval query: a superseded chunk must
   not take one of the k places and then be thrown away.
5. Answers to `include_superseded` requests and normal ones are cached
   separately.

## Part B: a cost cap per request

`POST /answer` accepts `max_cost_usd` (a number greater than 0; optional).

1. The **worst case** of the request (every input token of the prompt that
   is actually sent, plus the answer's `max_tokens` of output, priced as
   the model) must not exceed `max_cost_usd`.
2. When the full context is too expensive, drop the **lowest-ranked**
   sources until it fits. The answer is built from what's left.
3. If even a single source doesn't fit, respond **402** with a message, and
   don't call the LLM.
4. The cap is part of the answer cache key.

## Part C: the held-out set

`eval/holdout.jsonl` has 25 questions you haven't tuned on (and shouldn't
now: don't read it until parts A and B are done). The tests post every
question to `/answer` with `max_cost_usd: 0.012` and default settings
otherwise, using the fake LLM, and require:

| Gate | Threshold |
|---|---|
| answerable questions answered with every expected fact | ≥ 80% |
| questions refused exactly when unanswerable | ≥ 84%, and every unanswerable one refused |
| answerable questions with an evidence document among `sources` | ≥ 90% |
| superseded documents among any response's `sources` | none |
| every response's `cost_usd` | ≤ the cap |
| the day's ledger (`/usage`) | equal to the sum of the responses' `cost_usd`, and ≤ $0.06 |

**How these gates were set, honestly.** The fake LLM and its refusal
threshold were tuned on the dev set in lesson 08, and frozen before the
held-out set was written. The gates and the 0.012 cap were then set from
the reference solution's held-out run: 18 of 21 answerable questions
correct, 24 of 25 refusals right, evidence retrieved for 20 of 21, $0.050
in total. That leaves about one question of margin on each gate. Two
consequences:

- The gates are deterministic, not lenient. Any solution that meets parts
  A and B exactly gets the reference numbers. If a held-out gate fails by
  one question, compare which sources your capped requests keep with part
  B's rules before you look anywhere else.
- At full context (no cap), the reference solution answers one of the
  unanswerable held-out questions. The cap happens to leave out the
  source that misleads the fake. That isn't something to be proud of:
  it's the dev-set tuning from lesson 08 failing to generalise, which is
  what a held-out set is for. Say so in your write-up (question 2 below).

Never change the fake, its threshold or these gates to make a held-out
test pass. That would turn the held-out set into a second dev set.

## Done when

```bash
pytest --assignment boss
pytest
```

And you've written down, in a few paragraphs:

1. The dev-set numbers before and after part A
   (`python -m ragservice.evals retrieval` and `answers`). Did anything get
   *worse*?
2. What the cap did to the held-out answers: which questions lost sources,
   and did any of them lose the answer?
3. If you have an API key: the same held-out run against Claude
   (`RAG_LLM_PROVIDER=anthropic`). What did it cost, and which of the fake's
   failures did it fix?

## Stretch

- Rank superseded documents *below* current ones instead of removing them,
  and compare on the dev set.
- Make `max_cost_usd` also lower `max_tokens` when that's cheaper than
  dropping context. When is it?
- Report the cost per *correct* answer for three settings of
  `max_context_tokens`. Which is cheapest per correct answer, as opposed to
  per request?
