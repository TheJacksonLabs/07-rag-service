# Lesson 06: Building an Eval Set

> **Code for this lesson:** `git checkout lesson-06`
> Files: `eval/dev.jsonl`, `src/ragservice/evals/dataset.py`, `src/ragservice/evals/metrics.py`, `src/ragservice/evals/__main__.py`, `tests/test_evals.py`

At the end of lesson 05 you had three examples where reranking helped and
one where it hurt, and no way to say whether to turn it on. That's the
normal state of most RAG projects: someone tries five questions, likes the
answers, ships. Then a user asks question six.

The fix is the same one you've used since repo 01: **tests**. Not unit
tests with exact expected outputs (search results aren't exact), but an
**eval set**: a fixed list of realistic questions, each labelled with what a
correct result must contain, and metrics that turn "seems better" into a
number. Building that list is unglamorous and it's the most valuable thing
in this repo. Code changes come and go; a good eval set is how you know
whether they were improvements.

## What to evaluate

A RAG system has two stages, and they fail differently:

1. **Retrieval:** did the right passages make it into the top k?
2. **Generation:** given those passages, is the answer correct, grounded in
   them, and properly cited, or a refusal when it should be?

Measure them **separately**. If the answer is wrong, you need to know
whether the passage was never retrieved (a search problem) or was
retrieved and misread (a prompt or model problem). They have different
fixes, and an end-to-end score alone can't tell you which you need. This
lesson and the next are about retrieval; lesson 08 adds answer metrics
to the same eval set.

## The format

`eval/dev.jsonl`, one question per line:

```json
{"id": "dev-03", "category": "superseded",
 "question": "What is the meal limit per day on a business trip?",
 "evidence": [{"sources": ["handbook/expenses.md"], "quote": "eur 60 per day"}],
 "answer": ["EUR 60"], "answerable": true}
```

- **`evidence`** says what retrieval must find: a quote, and the
  document(s) it must come from. A retrieved chunk *covers* an evidence
  item if it comes from one of the sources and contains the quote.
- **`answer`** lists facts a correct answer must contain (lesson 08).
- **`category`** lets you break results down: an average hides that
  identifiers are perfect and paraphrases are terrible.
- **`answerable: false`** marks questions the corpus can't answer. The
  right response to them is a refusal.

JSONL, not one big JSON array, so a diff shows exactly which questions
changed, and merging two people's additions doesn't conflict.

### Label by quote, not by chunk ID

The obvious label is "the right answer is chunk 123". Don't. Chunk IDs
change every time the chunker or the document does (lesson 03), and a label
that breaks whenever you try a new chunk size makes the eval useless for
exactly the experiment you most want to run. A **document plus a quote** is
stable across every chunker:

```python
def covers(result: SearchResult, item: EvalItem) -> set[int]:
    text = normalize(f"{result.heading} {result.content}")
    return {
        i for i, ev in enumerate(item.evidence) if result.source in ev.sources and normalize(ev.quote) in text
    }
```

`normalize` lowercases and strips Markdown emphasis, table pipes and
whitespace, so `**EUR 60 per day**` matches `eur 60 per day` whatever the
formatting. Two consequences to keep in mind when you write quotes:

- **Specific enough.** "30 days" appears in a dozen places; a chunk that
  contains it doesn't necessarily answer the question. Quote the phrase
  that *is* the answer: "within 30 days of the purchase".
- **Short enough.** A fixed-size chunker can cut a long quote in half, and
  then no chunk "contains" it. A few words is right.

The source matters too. The 2025 expenses policy contains "eur 75 per day";
labelling the meal question with `handbook/expenses.md` only means a search
that finds the 2025 policy scores zero, which it should.

## What questions to write

Write the questions your users will ask, in their words, not the
documents' words. Then make sure the set covers the ways retrieval fails.
The dev set's categories:

| Category | Example | Why it's hard |
|---|---|---|
| lookup | How long are idempotency keys remembered? | the baseline: a fact in one place |
| paraphrase | Can I expense a beer with dinner on a business trip? | shares no words with "Alcohol is not reimbursed" |
| identifier | What does ERR-5003 mean? | exact tokens, no meaning for embeddings |
| table | How quickly must a SEV1 page be acknowledged? | the answer is a table cell |
| deep | What is the maximum number of payments-api replicas the autoscaler allows? | one line in a long runbook |
| postmortem | How many refunds were affected by the August 2026 refund rounding bug? | dates and numbers, many similar documents |
| superseded | How many days of paid time off does a full-time employee get per year? | an older document gives a different answer |
| unanswerable | Which airline does Larkspur have a corporate discount with? | the right answer is "I don't know" |

Where do real questions come from? In order of value: **real user
questions** (logs, support tickets, Slack), **failures** (every bug report
becomes an eval question, like a regression test), and **written by
people who know the documents**. You can ask an LLM to generate questions
from chunks, which is fast and useful for coverage, but generated questions
tend to reuse the chunk's own words, which flatters keyword and vector
search alike. Read and edit every one.

### Leakage

`validate` rejects a question that contains its own evidence quote. "Is
the meal limit EUR 60 per day?" isn't a test of search: the answer is in
the question. Subtler leakage is copying the document's phrasing ("What is
the **home office stipend**?" when the heading says "Home office
stipend"); it's allowed, but a set made only of such questions measures
string matching, not understanding.

### Unanswerable questions

Without them, a system that always answers *something* looks perfect. With
them, you measure whether it knows when to stop. Make them plausible: a
question about a Berlin office or crypto payouts is close enough to the
corpus to tempt a model into answering.

## The metrics

`src/ragservice/evals/metrics.py` scores one question's top k results.
Everything is computed from **gains**: for each rank, 1 if the result
covers evidence not already covered, else 0. Finding the same fact twice
earns nothing.

```python
assert gains([res("alpha"), res("alpha again"), res("x"), res("beta")], it) == [1, 0, 0, 1]
```

**Recall@k**: the share of evidence items found in the top k. "Did the
answer make it into the prompt?" This is the metric that matters most for
RAG: if the fact isn't retrieved, no model can answer from it.

**MRR** (mean reciprocal rank): 1 divided by the rank of the first result
with evidence. 1.0 if it's first, 0.5 if second, 0 if absent. It rewards
putting the answer at the top, which matters when you retrieve few chunks
or when the model pays more attention to the first ones.

**nDCG@k** (normalised discounted cumulative gain): every gain counts,
discounted by `1 / log2(rank + 1)`, divided by the best possible score:

```
results:   x      alpha    y      beta        (evidence: alpha, beta)
gains:     0      1        0      1
discount:  1      0.63     0.5    0.43
DCG = 0.63 + 0.43 = 1.06     ideal (both at the top) = 1 + 0.63 = 1.63     nDCG = 0.65
```

nDCG is the most complete (it sees every result's position) and the
least intuitive. Report recall and MRR to humans; use nDCG to break ties.

Unanswerable questions have no evidence, so they're excluded from
retrieval metrics. They come back in lesson 08.

## How big, and how noisy

The dev set has 42 questions, 38 answerable. One question is 2.6
percentage points of recall. So a change that moves recall from 0.92 to
0.95 might be one lucky question; assignment 07 builds the test that tells
you. Some rules of thumb:

- **30–50 questions** is enough to catch big regressions and compare
  strategies that differ a lot. It's what one person can write and check
  in an afternoon. Start there.
- **Hundreds** before you trust small differences.
- **Look at the failures, not just the average.** Five failed questions
  you've read teach you more than a third decimal place.

### A held-out set

If you tune your system on the dev set long enough, you'll get good at the
dev set: every tweak that fixes one of its questions is kept, whether or
not it generalises. That's overfitting, done by hand. The defence is a
**held-out set** you don't look at while tuning, and use only to confirm
the final result. The boss is graded on one: 25 questions you won't see
until then.

## Try it

```bash
python -m ragservice.evals check eval/dev.jsonl
```

```
42 questions, 38 answerable
  deep            4
  identifier      4
  lookup         17
  paraphrase      5
  postmortem      2
  superseded      4
  table           2
  unanswerable    4
```

Then:

1. Read all 42 questions in `eval/dev.jsonl`. For three of them, open the
   source document and find the quote.
2. Break a label on purpose (change `"eur 60 per day"` to `"eur 65 per
   day"`) and run `check` again. Imagine that typo going unnoticed: every
   configuration would score 0 on that question, and you'd conclude search
   was worse than it is.
3. In a Python shell, score one search by hand:

```python
from ragservice.db import connect
from ragservice.embeddings import HashingEmbedder
from ragservice.evals.dataset import load_eval_set
from ragservice.evals.metrics import score_retrieval
from ragservice.search import SearchConfig, search

conn = connect("postgresql://postgres:postgres@localhost:55433/ragservice")
item = next(i for i in load_eval_set("eval/dev.jsonl") if i.id == "dev-13")
results = search(conn, HashingEmbedder(), item.question, SearchConfig(mode="vector"))
score_retrieval(results, item, k=5)
```

   Then with `mode="keyword"`. Lesson 07 does this for every question and
   configuration at once.

## Common mistakes

- **No eval at all.** "It looked good on the five questions I tried."
- **Labelling chunk IDs.** The labels break the first time you re-chunk.
- **Vague quotes** that appear everywhere, and long ones that chunking
  cuts.
- **Only questions in the documents' own words.** Real users paraphrase.
- **No unanswerable questions**, so refusing is never rewarded.
- **Tuning on the set you report.** Keep a held-out set.
- **Trusting labels you didn't check.** Validate them like code; `check`
  runs in the test suite (`test_the_dev_set_is_valid`).

## Summary

- Evaluate retrieval and generation separately, on the same questions.
- An eval item is a question, evidence (document + quote), answer facts, a
  category, and whether it's answerable.
- Label by quote, so labels survive re-chunking.
- Cover the ways retrieval fails: paraphrase, identifiers, tables, deep
  facts, outdated duplicates, unanswerable questions.
- Recall@k (was it found?), MRR (how high?), nDCG (all positions).
- Small sets are noisy: read failures, keep a held-out set.

**Assignment:** [A06: write your own eval questions](../assignments/A06-eval-questions.md).
**Next:** [Lesson 07: measuring and improving retrieval](07-measuring-retrieval.md).
