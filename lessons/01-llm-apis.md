# Lesson 01: How LLM APIs Work

> **Code for this lesson:** `git checkout lesson-01`
> Files: `src/ragservice/llm/` (`base.py`, `tokens.py`, `pricing.py`, `fake.py`, `anthropic_provider.py`, `__main__.py`), `src/ragservice/prompt.py`, `src/ragservice/text.py`, `src/ragservice/config.py`, `tests/test_llm.py`, `tests/test_text.py`

Before retrieving anything, you need to know what you're feeding. An LLM
API looks like magic from the outside and like an ordinary HTTP API from
the inside: you POST some JSON, you get JSON back, you pay per unit. This
lesson is about those units, the limits on them, and how to put the whole
thing behind an interface so your service (and your tests) don't care which
model is on the other end.

## One request, end to end

Here's what the service will send to Claude, in the SDK's terms:

```python
client.messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    system="You answer questions ... Answer only from the sources ...",
    messages=[
        {"role": "user", "content": "<source id=\"1\" ...>...</source>\n\n<question>...</question>"},
    ],
)
```

And what comes back (trimmed):

```json
{
  "model": "claude-opus-5-5",
  "content": [{"type": "text", "text": "Up to EUR 60 per day, including tips [1]."}],
  "stop_reason": "end_turn",
  "usage": {"input_tokens": 455, "output_tokens": 19}
}
```

Five things to notice.

**1. The API is stateless.** There's no session. The model remembers
nothing between requests: a chat app that "remembers" sends the *whole
conversation* every time, as a list of `user` and `assistant` messages. For
RAG that's good news: every question is one self-contained request.

**2. The system prompt is the operator's voice.** `system` holds the rules
(answer only from the sources, cite them, say you don't know). The `user`
message holds the data for this request. Keep instructions in `system` and
data in `user`; lesson 08 explains why that matters when the data itself
contains instructions.

**3. Everything is measured in tokens.** Not characters, not words.

**4. `max_tokens` is a hard cap on the output**, not a target. If the model
hits it, the answer is cut off mid-sentence and `stop_reason` says
`max_tokens`. Always check `stop_reason` before trusting the text. (On
current Claude models the cap covers the model's *thinking* as well as
the answer: see "Thinking and effort" below.)

**5. `usage` is the bill.** Every response tells you exactly how many tokens
you were charged for.

## Tokens

Models read and write **tokens**: pieces of text from a fixed vocabulary of
tens of thousands of entries. Common words are one token; rare words, names
and numbers break into several. Roughly:

| Text | Tokens (approx.) |
|---|---|
| `the` | 1 |
| `Larkspur` | 2–3 |
| `4242 4242 4242 4242` | 8–10 |
| one page of English prose | 400–600 |

The exact split depends on the model's tokenizer, and different model
generations use different tokenizers: the same text can cost 30% more
tokens on one model than another. So there are two ways to count:

- **Exactly:** ask the provider. Claude has a `count_tokens` endpoint
  (`AnthropicLLM.count_tokens` calls it), and every response's `usage` is
  exact.
- **Approximately:** about four characters per token for English prose.
  That's what `src/ragservice/llm/tokens.py` does:

```python
CHARS_PER_TOKEN = 4

def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text) / CHARS_PER_TOKEN)
```

The estimate is good enough for budgeting ("will these five chunks fit in
3,000 tokens?") and bad for billing. Never count Claude tokens with another
vendor's tokenizer library: it's a different vocabulary, and it undercounts.

## Context windows

The **context window** is how many tokens the model can look at in one
request: system prompt + all messages + the answer it writes. Current Claude
models have a window of one million tokens, about 2,500 pages. Our whole
corpus is around 20,000 tokens. So why not paste all of it into every
request and skip retrieval entirely?

1. **Cost.** You pay for every input token on every request. 20,000 tokens
   of corpus per question is 50 times more than 400 tokens of relevant
   passages. With a real corpus (a company wiki is easily 50 million
   tokens) it doesn't fit at all.
2. **Latency.** More input takes longer to process before the first output
   token.
3. **Quality.** Models answer better from a few relevant passages than from
   a haystack. Irrelevant context is a distraction, and an outdated policy
   sitting next to the current one is an invitation to quote the wrong one.

That's the case for RAG in three lines. `pricing.py` refuses requests that
can't fit, before sending them:

```python
def check_fits(model: str, input_tokens: int, max_tokens: int) -> None:
    window = CONTEXT_WINDOWS.get(model)
    ...
    if input_tokens + max_tokens > window:
        raise ContextWindowExceeded(...)
```

## Cost

Prices are per million tokens (MTok), and **output costs more than input**:

```python
PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_read=0.20, cache_write=5.00),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
    "claude-haiku-5-5": Price(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
}
```

Work one out. A typical RAG answer here is about 3,000 input tokens (system
prompt, five chunks, the question) and 100 output tokens:

```
Opus:   3,000 × $4/M  + 100 × $20/M  = $0.012  + $0.002  = $0.014
Haiku:  3,000 × $0.1/M + 100 × $0.5/M = $0.0003 + $0.00005 = $0.00035
```

Notice that for RAG, **input dominates**: you send a lot of context and get
a short answer. So the biggest cost lever is how much context you retrieve
(lessons 03, 08 and 09), not how terse the answer is. A thousand employees
asking ten questions a day on Opus is about $140 a day; that's worth
engineering for, which is lesson 09.

Which model to use is a product decision, not a coding one. This repo
defaults to `claude-opus-5-5` and makes it a setting (`RAG_LLM_MODEL`); the
eval harness in lesson 07 is how you'd find out whether a cheaper model is
good enough for your questions.

### Thinking and effort

Current Claude models can think before answering, and thinking tokens are
billed as output tokens. You don't switch thinking on or off on Opus 5.5;
you set an **effort** level (`low` to `max`), which controls how much it
thinks. Answering from a few retrieved paragraphs is easy work, so the
adapter uses `low` by default (`RAG_LLM_EFFORT`). Raise it when an eval says
it helps, not on a hunch.

Thinking also counts against `max_tokens`, even though its text isn't
returned to you. From lesson 09 the API answers with `max_tokens=512`
(`answer_max_tokens` in `config.py`): plenty for a one-paragraph answer at `low`
effort, but if you raise the effort and start seeing `stop=max_tokens` on
short answers, that's where the tokens went. Raising `max_tokens` raises
the worst-case cost of every request too (assignment 01 and lesson 09
budget on it), which is why it isn't simply set to something huge.

## Streaming

A 300-token answer takes a few seconds to generate. Without streaming, the
user stares at a spinner for all of it; with streaming, the first words
appear in a fraction of a second. Same total time, very different
experience. **Time to first token** is the latency users feel.

The API streams with server-sent events: a series of small JSON events
(`content_block_delta` with a few characters of text each), then a final
message with the usage. Our interface turns that into a Python iterator:

```python
def stream(self, system, messages, max_tokens) -> Iterator[TextDelta | Completion]:
    """Yield the answer as it is generated: TextDelta pieces, then one
    final Completion with the usage."""
```

You only learn the final usage (and the stop reason) at the end, so code
that meters cost must wait for the `Completion`.

## The provider interface

`src/ragservice/llm/base.py` is the seam between the service and any model:

```python
class LLMProvider(Protocol):
    model: str

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion: ...
    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]: ...
    def count_tokens(self, system: str, messages: list[Message]) -> int: ...
```

`Message`, `Usage` and `Completion` are our own small dataclasses, not the
SDK's types. The rest of the service never imports `anthropic`, so:

- tests run against a fake with no network and no key;
- switching model or vendor is one new class;
- the vendor's response format (content blocks, nullable cache counters,
  new stop reasons) is translated in one place.

`make_llm` in `llm/__init__.py` picks the implementation once, at startup:
Claude when `ANTHROPIC_API_KEY` is set, the fake otherwise (or whatever
`RAG_LLM_PROVIDER` forces).

### The Anthropic adapter

`src/ragservice/llm/anthropic_provider.py` is the only file that touches
the SDK. The interesting part is the request:

```python
return {
    "model": self.model,
    "max_tokens": max_tokens,
    "system": system,
    "messages": [{"role": m.role, "content": m.content} for m in messages],
    "output_config": {"effort": self.effort},
    "betas": [FALLBACK_BETA],
    "fallbacks": "default",
}
```

`fallbacks` deserves a word. Safety classifiers occasionally decline a
request (HTTP 200, `stop_reason: "refusal"`), sometimes wrongly. With
server-side fallbacks enabled, the API re-runs a declined request on a
fallback model inside the same call. It's a beta feature, so the request
goes through `client.beta.messages`. The adapter still handles a
`refusal` stop reason (no text, never a partial answer), because a fallback
can decline too.

A fallback changes the bill in two ways, and the adapter handles both.
The response's `model` names the model that actually answered, which is
not the one you asked for, so `pricing.py` knows the prices of the
fallback models as well. And the top-level `usage` only covers the attempt
that answered; the declined attempt is listed in `usage.iterations` and
can be billed too, so after a fallback the adapter adds up every attempt.
(Claude Haiku has no server-side fallback, so for Haiku the adapter
doesn't ask for one.)

Things the adapter deliberately doesn't send: `temperature` (not accepted
by current models) and a `thinking` block (on Opus 5.5 thinking is always
adaptive; effort is the control). And no retry loop: the SDK already retries
rate limits and server errors with backoff.

When even the retries fail, the SDK raises its own exceptions
(`RateLimitError`, `OverloadedError`, `APIConnectionError`,
`AuthenticationError`, ...). The adapter turns them into one exception of
ours, `LLMError`, with a `retryable` flag: `True` for "try again later"
(rate limits, overload, 5xx, network), `False` for "this will never work"
(a bad key, an unknown model, an invalid request). The API turns those into
**503** and **502** responses instead of a bare 500, and nothing outside
the adapter needs to know the SDK's exception classes.

Credentials are the SDK's job too. `anthropic.Anthropic()` finds
`ANTHROPIC_API_KEY`, or a profile saved by `ant auth login`. Never put a key
in code or in a committed file.

### The fake

`src/ragservice/llm/fake.py` is an **extractive** answerer. It finds the
`<source>` blocks and the `<question>` in the prompt, splits the sources
into sentences, and returns the sentence that covers the most of the
question, with a citation:

```python
n = len(candidates)
df = Counter(t for _, _, ts in candidates for t in ts & question_terms)
weight = {t: math.log(1 + n / df[t]) if df[t] else math.log(1 + n) for t in question_terms}
...
best = max(candidates, key=score)
if score(best) / total < MIN_COVERAGE:
    return REFUSAL
return f"{best[1]} [{best[0]}]"
```

Each question term is weighted by how rare it is in the sources (a match on
"chargeback" means more than a match on "policy"), and a term the sources
never mention counts against the answer. If the best sentence covers less
than half of the weighted question, the fake refuses with the exact
sentence the system prompt asks for. The "terms" come from
`src/ragservice/text.py`: lowercased words, stopwords dropped, crudely
stemmed so "refunds" and "refunded" match. Lesson 02 uses the same module.

It reports usage with the four-characters-per-token estimate and prices it
as the model it stands in for, so cost numbers in tests and lessons are
realistic.

Why go to this much trouble for a fake? Because a fake that returns
`"42"` tests nothing. This one is deterministic, it's grounded (it can only
use the context you retrieved), and it refuses like the real thing. When
retrieval is bad, its answers are visibly bad. That's what makes the eval
numbers in later lessons mean something.

## Try it

```bash
python -m ragservice.llm "What is the meal limit when travelling?"
```

```
I don't know based on the provided documents.

[fake: claude-opus-5-5] stop=end_turn input=165 output=12 tokens, cost=$0.000900
```

No sources, no answer. Now do retrieval by hand:

```bash
python -m ragservice.llm --source corpus/handbook/expenses.md "What is the meal limit when travelling?"
```

```
Meals while travelling: up to EUR 60 per day (CAD 90), including tips. [1]

[fake: claude-opus-5-5] stop=end_turn input=455 output=19 tokens, cost=$0.002200
```

Then:

1. Ask the same question with `--source corpus/handbook/expenses-2025.md`.
   Same confidence, wrong number (EUR 75). Retrieval decides the answer.
2. Ask about parental leave with only the expenses document. The fake
   refuses. That's the behaviour you want from the real model too.
3. Put both expenses documents in as sources, in both orders. What does the
   fake answer, and what does the system prompt tell a real model to do?
4. Try `--max-tokens 5` and look at `stop` in the report.
5. Read `tests/test_llm.py`: the Anthropic adapter is tested with a stub
   client, so the request shape is checked without a network.

If you have an Anthropic account, sign in with `ant auth login` (or export
`ANTHROPIC_API_KEY`), set `RAG_LLM_PROVIDER=anthropic`, and run the same
commands against Claude. Compare the token counts with the estimates.

## Common mistakes

- **Trusting the text without checking `stop_reason`.** A `max_tokens`
  answer is truncated; a `refusal` has no answer at all.
- **Estimating tokens with the wrong tokenizer.** Estimates are for
  budgeting; `usage` is the truth.
- **Treating output as the main cost.** In RAG, input usually dominates.
  Count the context you send.
- **Calling the vendor SDK from everywhere.** One adapter, one interface.
  Otherwise every test needs a network and a key.
- **Writing a retry loop around the SDK.** It already retries 429s and
  5xx with backoff; yours would multiply the attempts.
- **Committing a key.** Keys come from the environment or `ant auth
  login`, never from code.

## Summary

- An LLM API call is stateless: system prompt + messages in, content blocks
  + stop reason + usage out.
- Everything is in tokens: limits, prices and context windows. Estimate for
  budgeting (~4 characters per token), read `usage` for the truth.
- Output tokens cost more, but RAG requests are dominated by input: the
  context you retrieve is the bill.
- Streaming improves time to first token; usage arrives at the end.
- Put providers behind an interface; the fake is deterministic, grounded
  and refuses, so tests and evals mean something.

**Assignment:** [A01: a cost meter](../assignments/A01-cost-meter.md).
**Next:** [Lesson 02: embeddings](02-embeddings.md).
