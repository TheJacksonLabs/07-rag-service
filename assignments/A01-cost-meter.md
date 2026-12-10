# Assignment 01: A Cost Meter

**Goal:** wrap any LLM provider in a meter that adds up usage and cost, and
refuses a request *before* sending it if its worst case could blow the
budget.

**Time:** about 1 hour (day 146, after lesson 01).
**Start from:** `git checkout -b a01 lesson-01`

## The task

Create `src/ragservice/llm/meter.py` with:

```python
class BudgetExceeded(Exception): ...

class CostMeter:
    def __init__(self, inner: LLMProvider, limit_usd: float | None = None): ...
```

`CostMeter` **is** an `LLMProvider` (the decorator pattern): code that uses
a provider can't tell the difference.

### Pass-through

- `model` and `name` are the inner provider's.
- `complete(...)`, `stream(...)` and `count_tokens(...)` return exactly what
  the inner provider returns.

### Accounting

- `calls`: how many completions were recorded (0 at the start).
- `usage`: a `Usage` with the totals of every recorded completion
  (`Usage(0, 0)` at the start).
- `spent_usd`: the sum of each completion's cost, priced with
  `cost_usd(completion.model, completion.usage)`. Use the **completion's**
  model, not the meter's: with fallbacks, the model that answered may differ.
- `by_model()`: a `dict` from model name to that model's total `Usage`.
  Empty before any call.
- `stream(...)` is metered too: record the final `Completion` as it passes
  through.

### The budget

- With `limit_usd=None` there is no limit, and `remaining_usd` is `None`.
- Otherwise `remaining_usd` is `limit_usd - spent_usd`.
- Before every call, compute the **worst case**: every input token (from
  `count_tokens`) plus `max_tokens` of output, priced as the meter's `model`.
  If `spent_usd + worst case > limit_usd`, raise `BudgetExceeded` with a
  message that includes the amounts (with a `$`), and **don't call the inner
  provider**. Exactly at the limit is allowed.
- For `stream`, the check happens before the first piece is yielded.

## Done when

```bash
pytest --assignment a01
pytest
```

## Hints

<details>
<summary>Hint 1: why the worst case?</summary>

You only learn the real output size after the call, and then the money is
spent. The worst case is the most this call can cost, so checking it first
guarantees you never go over. The price is that you sometimes refuse a call
that would actually have fitted.

</details>

<details>
<summary>Hint 2: streaming and generators</summary>

If `stream` is a generator function (it contains `yield`), its body doesn't
run until the caller asks for the first item. That's exactly when the
budget check should happen. Pass every event through and record the
`Completion` when you see it.

</details>

<details>
<summary>Hint 3: totals per model</summary>

`collections.defaultdict(lambda: Usage(0, 0))` and `Usage.__add__` do most
of the work.

</details>

## Think about it

1. A user's request is refused because its worst case is $0.03 over budget,
   but it would have cost $0.004. How would you make the meter less
   pessimistic without risking overspend? (Lower `max_tokens`? Reserve and
   refund?)
2. Two requests run at the same time on two threads. Can they both pass the
   check and together overspend? How would you fix it?
