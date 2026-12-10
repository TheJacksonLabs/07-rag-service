# Assignment 02: Diverse Results with MMR

**Goal:** implement **maximal marginal relevance**, the standard way to stop
a search from returning five copies of the same thing.

**Time:** about 1 hour (day 147, after lesson 02).
**Start from:** `git checkout -b a02 lesson-02`

## Why

Top-k by similarity has a blind spot: if two results are near-identical,
both rank high, and the second one tells the reader nothing new. With the
Larkspur corpus this happens constantly: the 2025 and current PTO policies,
overlapping chunks of one page (lesson 03), runbooks that share their
boilerplate. When you only have room for five passages in a prompt,
duplicates waste it.

MMR picks results one at a time. Each next pick maximises:

```
lambda * sim(query, candidate)  -  (1 - lambda) * max(sim(candidate, already_picked))
```

With `lambda = 1` it's plain relevance ranking; with `lambda = 0` it only
cares about being different from what's already picked.

## The task

Create `src/ragservice/embeddings/mmr.py` with:

```python
def mmr(query: np.ndarray, candidates: np.ndarray, k: int, lambda_: float = 0.5) -> list[int]:
```

- `query` is a unit vector of shape `(dim,)`; `candidates` has shape
  `(n, dim)` with unit rows. Similarity is the dot product.
- Returns the **indices** of up to `k` candidates, in the order picked.
  Never the same index twice.
- The first pick is the most relevant candidate (the second term is 0 when
  nothing is picked yet).
- Ties go to the **lower index**.
- `k <= 0` or no candidates: `[]`. `k > n`: all `n` indices.
- `lambda_` outside `[0, 1]`: `ValueError`.

## Done when

```bash
pytest --assignment a02
pytest
```

## Hints

<details>
<summary>Hint 1: precompute</summary>

`candidates @ query` gives every relevance score at once, and
`candidates @ candidates.T` every pairwise similarity. Then the greedy loop
only does lookups.

</details>

<details>
<summary>Hint 2: deterministic ties</summary>

Loop over remaining indices in ascending order and replace the best only
when a score is strictly greater.

</details>

## Think about it

1. MMR is O(k × n) after the precomputation. Where in a search pipeline
   would you apply it: to the whole corpus, or to the top 50 candidates?
2. The 2025 and 2026 PTO policies are near-duplicates with *different
   numbers*. Is removing one of them a good thing? (The boss comes back to
   this.)
