# Assignment 05: Linear Fusion

**Goal:** implement the main alternative to RRF, a weighted sum of
normalised scores, and make it selectable per search.

**Time:** about 1.5 hours (day 151, after lesson 05).
**Start from:** `git checkout -b a05 lesson-05`

## Why

RRF throws away the scores and keeps only ranks. That's robust, and also
wasteful: if vector search's #1 has similarity 0.62 and its #2 has 0.18,
it's very sure about #1, and RRF can't see that. **Linear fusion** keeps
the score gaps: rescale each list's scores to 0–1, then take a weighted
sum. The weight lets you lean towards the retriever that works better on
your data, which lesson 07's harness will let you measure.

## The task

### 1. `fuse_linear`

In `src/ragservice/fusion.py`:

```python
def fuse_linear(result_lists: list[list[SearchResult]], weights: list[float]) -> list[SearchResult]:
```

1. **Min-max normalise** each list on its own: `(score - min) / (max - min)`,
   so its best result gets 1 and its worst 0. If every score in a list is
   equal, they all normalise to 1. An empty list contributes nothing.
2. A chunk that's missing from a list gets **0** for that list.
3. The fused score is the **weighted sum** over lists.
4. Return each chunk once (the first object seen for it, with `score`
   replaced by the fused score), sorted by fused score descending, **ties
   by chunk id ascending**.
5. `ValueError` if the number of weights differs from the number of lists,
   or any weight is negative.

### 2. In search and the API

- `SearchConfig` gets `fusion: Literal["rrf", "linear"] = "rrf"` and
  `vector_weight: float = 0.5`.
- In hybrid mode with `fusion="linear"`, fuse the vector and keyword lists
  (each `candidates` long, as RRF does) with weights
  `[vector_weight, 1 - vector_weight]`.
- `POST /search` accepts `fusion` (`"rrf"` or `"linear"`, default `"rrf"`)
  and `vector_weight` (0 to 1, default 0.5).

## Done when

```bash
pytest --assignment a05
pytest
```

## Hints

<details>
<summary>Hint 1: start from rrf</summary>

`rrf` already has the shape you need: a dict of scores by chunk id, a dict
of the first result seen, and a sort with a tie-breaker. Only the scoring
line changes.

</details>

<details>
<summary>Hint 2: vector_weight = 1</summary>

With weight 1 for vectors and 0 for keywords, the fused order must be the
vector order. Check that chunks found only by keyword search (score 0)
don't jump ahead of vector results through tie-breaking. (They can't, as
long as every vector result except the last has a positive normalised
score. Why does the last one not matter for k=5?)

</details>

## Think about it

1. Min-max normalisation makes a list's worst result 0 even if it's quite
   relevant, and its best 1 even if it's poor. When does that mislead the
   fusion? What would z-score normalisation change?
2. After lesson 07, measure `fusion="linear"` at weights 0.3, 0.5 and 0.7
   against RRF on the dev set. Which wins, and by how much? Is the
   difference bigger than the noise (assignment 07)?
