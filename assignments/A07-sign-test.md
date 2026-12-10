# Assignment 07: Is It Really Better?

**Goal:** implement the **sign test**, so a comparison of two variants says
not just "B scored higher" but "B scored higher on 9 questions and lower on
2, and that split is unlikely to be luck".

**Time:** about 1 hour (day 153, after lesson 07).
**Start from:** `git checkout -b a07 lesson-07`

## Why

With 38 questions, one question moves recall by 0.026. Averages go up and
down with noise, and every RAG team has shipped a "+3%" that was one lucky
question. A paired test compares the variants *on the same questions*,
which removes most of the noise of which questions happened to be in the
set.

## The task

Create `src/ragservice/evals/stats.py`:

```python
@dataclass(frozen=True)
class SignTest:
    wins: int  # questions where b scored higher than a
    losses: int  # questions where b scored lower
    ties: int
    p_value: float

    def significant(self, alpha: float = 0.05) -> bool: ...


def sign_test(a: RunResult, b: RunResult, metric: str = "recall") -> SignTest: ...
```

1. Pair the two runs' `QuestionScore`s by `item_id`. If the two runs don't
   score exactly the same set of questions, raise `ValueError`. Their
   order doesn't matter.
2. Compare `metric` (any `QuestionScore` field: `recall`, `mrr`, ...) per
   question: a **win** if b's is higher, a **loss** if lower, else a tie.
3. Ties carry no information about which is better: drop them. With
   `n = wins + losses`, the p-value is the **exact two-sided binomial
   test** with probability 1/2:

   ```
   p = min(1, 2 × P(X ≤ min(wins, losses)))   where X ~ Binomial(n, 1/2)
   ```

   `P(X ≤ m) = sum over i = 0..m of C(n, i) / 2^n`.
4. If `n == 0` (all ties), the p-value is `1.0`.
5. `significant(alpha)` is `p_value < alpha`.
6. Exact for large `n` too (a thousand questions), without floating-point
   overflow.

## Done when

```bash
pytest --assignment a07
pytest
```

Then use it on the lesson's variants:

```python
from ragservice.db import connect
from ragservice.embeddings import HashingEmbedder
from ragservice.evals.__main__ import VARIANTS
from ragservice.evals.dataset import load_eval_set
from ragservice.evals.runner import run_retrieval
from ragservice.evals.stats import sign_test
from ragservice.rerank import LexicalReranker

conn = connect("postgresql://postgres:postgres@localhost:55433/ragservice")
items = load_eval_set("eval/dev.jsonl")
runs = {n: run_retrieval(conn, HashingEmbedder(), items, VARIANTS[n], LexicalReranker())
        for n in ["vector", "hybrid", "hybrid+rerank"]}
sign_test(runs["hybrid"], runs["hybrid+rerank"], "mrr")
```

## Hints

<details>
<summary>Hint 1: exact binomial with integers</summary>

`math.comb(n, i)` is an exact integer. Sum the combinations as integers and
divide by `2**n` only once, at the end. (Python integers don't overflow;
`0.5 ** n` underflows, and summing tiny floats loses precision.)

</details>

<details>
<summary>Hint 2: why min(1, ...)?</summary>

Doubling the one-sided tail double-counts the middle when wins equals
losses (or when n is tiny), and probabilities can't exceed 1.

</details>

## Think about it

1. The sign test ignores *how much* each question changed. When is that a
   strength, and when does it throw away information? (Look up the
   Wilcoxon signed-rank test.)
2. You compare 10 variants against a baseline and one has p = 0.04. How
   excited should you be? (Look up the multiple comparisons problem.)
3. How many questions would you need for a real 5% improvement in recall
   to show up as significant?
