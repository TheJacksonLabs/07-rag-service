# Lesson 07: Measuring and Improving Retrieval

> **Code for this lesson:** `git checkout lesson-07`
> Files: `src/ragservice/evals/runner.py`, `src/ragservice/evals/__main__.py`, `src/ragservice/embeddings/synonyms.py`, `src/ragservice/embeddings/hashing.py` (`VERSION`), `src/ragservice/ingest.py` (`--recreate`), `tests/test_runner.py`

You have an eval set and metrics. This lesson puts them to work: run every
question through every way of searching, put the numbers side by side,
read the failures, change one thing, and measure again. That loop,
**measure → read failures → hypothesise → change → re-measure**, is the
whole job of improving a RAG system. Everything else is detail.

## The runner

A **variant** is one way of searching: a collection (which fixes the
chunker and embedder) plus a `SearchConfig` (mode, k, rerank...):

```python
@dataclass(frozen=True)
class Variant:
    name: str
    collection: str = "default"
    config: SearchConfig = SearchConfig()
```

`run_retrieval` (`src/ragservice/evals/runner.py`) runs every answerable
question through `search()` and keeps, per question, recall@k, MRR, nDCG,
and two numbers about **cost**:

- **`context_tokens`**: how many tokens the top k results contain, which is
  roughly what putting them in the prompt would cost (lesson 01: in RAG,
  input dominates the bill).
- **`budget_recall`**: recall counting only the leading results that fit in
  a token budget (600 by default). A prompt has a fixed amount of room for
  context; this measures what fits.

Per-question scores, not just averages, because you'll want to read the
failures and compare runs question by question (assignment 07).

`python -m ragservice.evals` has named variants (`variants` lists them).
Collections the variants need are ingested on first use, so trying a new
chunking is one command.

## The numbers

```bash
python -m ragservice.evals compare eval/dev.jsonl vector keyword hybrid hybrid+rerank
```

```
38 answerable questions, budget=600 tokens

variant                        R@k     MRR    nDCG R@budget   tokens
vector                       0.947   0.719   0.778    0.947      307
keyword                      0.868   0.675   0.726    0.868      311
hybrid                       0.947   0.748   0.799    0.947      315
hybrid+rerank                0.974   0.840   0.874    0.974      322
```

Read it slowly.

- **Recall is high everywhere.** With k=5, the right chunk is usually
  *somewhere* in the results. The differences are in **MRR**: how high.
  Hybrid moves the right chunk up a little; reranking moves it up a lot
  (0.75 → 0.84 means the first relevant result went, on average, from
  rank ~1.33 to rank ~1.19).
- **Keyword search alone is the weakest**, as lesson 05's missing IDF
  predicted, yet adding it to vectors still helps: fusion uses its
  strengths (identifiers) without inheriting all its weaknesses.
- **Tokens barely move**: all four retrieve five chunks of similar size.

Break it down by category to see *where* each one works:

```bash
python -m ragservice.evals retrieval eval/dev.jsonl --variant keyword
```

Keyword search scores 1.0 on identifiers and loses on paraphrases. Every
average hides a story like that.

### Chunking, measured

```bash
python -m ragservice.evals compare eval/dev.jsonl hybrid+rerank whole/hybrid+rerank \
    fixed200/hybrid+rerank fixed100/hybrid+rerank md120/hybrid+rerank
```

```
variant                        R@k     MRR    nDCG R@budget   tokens
hybrid+rerank                0.974   0.840   0.874    0.974      322
whole/hybrid+rerank          1.000   0.895   0.922    0.868     1454
fixed200/hybrid+rerank       1.000   0.818   0.865    1.000      691
fixed100/hybrid+rerank       1.000   0.826   0.870    1.000      389
md120/hybrid+rerank          0.947   0.833   0.863    0.947      292
```

Here is a trap. **Whole documents win on recall and MRR.** Of course they
do: a whole document contains every quote in it, so retrieving the right
*document* counts as retrieving the right *passage*. Lesson 03 said whole
documents make bad vectors, and the vectors are worse; but the metric
can't see that, because five whole documents almost always include the
right one somewhere.

Now look at the last two columns: whole documents cost **1,454 tokens** per
question, four and a half times the markdown chunks, and with a 600-token
budget their recall drops to 0.868. Tighten the budget to 300:

```bash
python -m ragservice.evals compare eval/dev.jsonl hybrid+rerank whole/hybrid+rerank \
    fixed200/hybrid+rerank fixed100/hybrid+rerank md120/hybrid+rerank --budget 300
```

```
variant                        R@k     MRR    nDCG R@budget   tokens
hybrid+rerank                0.974   0.840   0.874    0.947      322
whole/hybrid+rerank          1.000   0.895   0.922    0.395     1454
fixed200/hybrid+rerank       1.000   0.818   0.865    0.868      693
fixed100/hybrid+rerank       1.000   0.826   0.870    0.947      389
md120/hybrid+rerank          0.947   0.833   0.863    0.947      292
```

At an equal cost, whole documents collapse to 0.395. **A metric that
ignores cost will always tell you to retrieve more.** Retrieval quality
has to be read next to what it costs, the same way a latency number means
nothing without the throughput it was measured at.

Two more honest observations:

- **Small fixed windows are competitive here.** fixed100 matches markdown
  chunks on recall at about 20% more tokens. Larkspur's documents are
  short and well structured, so structure-aware chunking's advantage is
  small on this corpus. On long documents with weak structure, the result
  could flip. That's why you measure on *your* corpus.
- **k is a cost dial.** `hybrid+rerank/k3` keeps 0.947 recall at 180
  tokens; `k10` gains nothing over k5 at twice the tokens.

The default stays markdown chunks with hybrid search and reranking: the
best recall-per-token, and the best MRR of the chunked variants.

## Reading failures

Averages tell you *whether*; failures tell you *why*.

```bash
python -m ragservice.evals retrieval eval/dev.jsonl --variant hybrid --failures
```

```
  dev-32 [postmortem] How long did the payments outage on 14 January 2026 last?
    wanted: '47 minutes' in postmortems/2026-01-payments-outage.md
    got:    handbook/pto-policy-2025.md ()
    got:    postmortems/2026-01-payments-outage.md (Summary)
    got:    handbook/pto-policy.md ()
    got:    handbook/offboarding.md (Your last weeks)
    got:    runbooks/payments-api-high-latency.md (4. Escalate)

  dev-37 [paraphrase] Can I expense a beer with dinner on a business trip?
    wanted: 'alcohol is not reimbursed' in handbook/expenses.md
    got:    handbook/travel.md (Travel insurance and safety)
    got:    handbook/expenses.md ()
    ...
```

**dev-32** is lesson 05's date problem: "January", "2026" and "last" pull in
the PTO policies, which keyword search can't discount without IDF. The
right document *is* retrieved, but its "Summary" chunk, not the one with
the duration in it. Reranking fixes this one.

**dev-37** fails in every variant. The answer is one line, "Alcohol is not
reimbursed", in a list of five limits. Nothing in the question says
"alcohol". Hypothesis: the embedder doesn't know a beer is alcohol. That's
cheap to test, so lesson 07's code adds a thesaurus group
(`src/ragservice/embeddings/synonyms.py`):

```python
"alcohol": ["alcohol", "beer", "wine", "drinks", "cocktail"],
```

and re-measures. Result: **no change.** The Limits chunk was ranked 7th by
vector search before the change and 7th after. The new concept feature
matches, but it's one feature among the chunk's sixty-odd, and the chunk is
*about* meals, taxis, books and client dinners. The hypothesis was wrong,
or at least insufficient, and the eval told us within seconds instead of
after a user complained. (A trained embedding model would probably have
handled "beer" → "alcohol" fine; this is a real limit of our toy embedder.
Smaller chunks didn't fix it either: md120 also misses it.)

Keep failed experiments' lessons, and be careful about keeping their code:
this change is harmless and stays as an example, but a pile of "fixes"
that each did nothing is how systems get mysterious.

### Changing the embedder means re-embedding

That thesaurus change alters the vector of any text mentioning beer or
wine. Vectors already stored were computed without it, so old and new
vectors no longer agree on what they mean. The same is true for any change
to an embedding model. So `hashing.py` now has a version in the
embedder's name:

```python
VERSION = 2
...
self.name = f"hashing-v{VERSION}-{dim}"
```

and the ingest refuses to mix it into a collection built by `v1`:

```
IngestError: collection 'default' uses markdown(max_tokens=300) / hashing-v1-512,
not markdown(max_tokens=300) / hashing-v2-512; use another collection name, or delete this one first
```

Rebuild with `python -m ragservice.ingest --recreate`. The eval command
rebuilds its own collections automatically. Searching is guarded too:
`POST /search` and `POST /answer` answer **409** for a collection built by
a different embedder than the one the service runs (`check_embedder` in
`ingest.py`), instead of comparing vectors from two different spaces and
returning confident nonsense. In production, you'd build
the new collection next to the old one, evaluate it, then switch reads
over, the same expand-and-contract pattern as a schema migration.

## Is the difference real?

hybrid+rerank's MRR is 0.840 versus hybrid's 0.748. Convincing? Count the
questions: reranking improved the rank on 9 questions, made it worse on 2,
and changed nothing on 27. If reranking did nothing, improvements and
regressions would be equally likely, like coin flips; 9 heads out of 11 is
fairly unlikely (about a 6.5% chance), but not impossible. Hybrid versus
plain vector: 7 better, 4 worse. That's what coin flips look like.

So with 38 questions: reranking is probably a real improvement; hybrid over
vector is *not demonstrated* on this set, even though the average went up.
Assignment 07 builds the test that does this arithmetic. The cure for "not
demonstrated" is more questions, especially in the categories where the
variants differ.

## Try it

1. Run the four basic variants and the chunking comparison yourself. Your
   numbers should match these exactly: everything is deterministic.
2. `--failures` on `keyword` and on `hybrid+rerank`. For one failure,
   write down a hypothesis and how you'd test it.
3. Run your own `eval/mine.jsonl` from assignment 06 through `hybrid` and
   `hybrid+rerank`. Did your predictions hold?
4. Add a variant to `VARIANTS` (for example `SearchConfig(mode="hybrid",
   rerank=True, candidates=10)`) and see what fewer candidates cost.
5. Change `rrf_k` (lesson 05 asked what it does): try 10 and 200.

## Common mistakes

- **Optimising a metric that ignores cost.** Retrieve more, score higher,
  pay more. Report tokens next to recall.
- **Reporting only averages.** Break down by category; read failures.
- **Declaring victory on a 0.03 difference with 38 questions.** Count wins
  and losses.
- **Changing two things at once**, then not knowing which one helped.
- **Keeping changes that didn't help** because they "should" have.
- **Re-embedding without versioning**, and silently mixing old and new
  vectors.

## Summary

- The loop: measure, read failures, hypothesise, change one thing,
  re-measure.
- Compare variants on the same questions, per question, with cost
  (tokens) beside quality.
- Whole documents game recall; at a fixed token budget, chunks win.
- Here: hybrid + reranking gives the best MRR at the same cost; the
  improvement from reranking is probably real, the one from hybrid alone
  isn't demonstrated on 38 questions.
- Version your embedder; a changed embedder means a new collection.

**Assignment:** [A07: is it really better?](../assignments/A07-sign-test.md).
**Next:** [Lesson 08: answering with citations](08-answering.md).
