"""What tokens cost.

Prices are per million tokens (MTok), in US dollars, and differ by model and
by kind of token. Output is the expensive part: generating a token costs
five times more than reading one. Reading tokens back from the prompt cache
is far cheaper than reading them fresh, and writing them into the cache
costs a little more (lesson 09).

These are list prices for the Claude API when this course was written.
Prices change: check the pricing page before you put numbers in front of
your finance team.
"""

from dataclasses import dataclass

from ragservice.llm.base import ContextWindowExceeded, Usage


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write: float  # 5-minute cache entries; 1-hour entries cost more


PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_read=0.20, cache_write=5.00),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
    # Haiku's price is for prompts up to 100K tokens; longer prompts cost more.
    "claude-haiku-5-5": Price(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
    # Not models we ask for, but models that can *answer*: when a safety
    # classifier declines a request, a server-side fallback (lesson 01)
    # re-runs it on one of these, and the response names it. Without their
    # prices, a fallback answer would be paid for and then crash the ledger.
    "claude-opus-5": Price(input=5.00, output=25.00, cache_read=0.50, cache_write=6.25),
    "claude-opus-4-8": Price(input=5.00, output=25.00, cache_read=0.50, cache_write=6.25),
    "claude-sonnet-5": Price(input=2.00, output=10.00, cache_read=0.20, cache_write=2.50),
}

# How many tokens of input (prompt plus history) each model can see at once.
CONTEXT_WINDOWS: dict[str, int] = {
    "claude-opus-5-5": 1_000_000,
    "claude-sonnet-5-5": 1_000_000,
    "claude-haiku-5-5": 1_000_000,
    "claude-opus-5": 1_000_000,
    "claude-opus-4-8": 1_000_000,
    "claude-sonnet-5": 1_000_000,
}


def price_of(model: str) -> Price:
    try:
        return PRICES[model]
    except KeyError:
        raise ValueError(f"no price known for model {model!r}; add it to PRICES") from None


def cost_usd(model: str, usage: Usage) -> float:
    """The cost of one request, in dollars."""
    p = price_of(model)
    return (
        usage.input_tokens * p.input
        + usage.output_tokens * p.output
        + usage.cache_read_input_tokens * p.cache_read
        + usage.cache_creation_input_tokens * p.cache_write
    ) / 1_000_000


def check_fits(model: str, input_tokens: int, max_tokens: int) -> None:
    """Refuse to send a request that can't fit: input plus the room reserved
    for the answer must fit in the context window. Failing here is free;
    failing at the API costs a round trip and an error to handle."""
    window = CONTEXT_WINDOWS.get(model)
    if window is None:
        raise ValueError(f"no context window known for model {model!r}")
    if input_tokens + max_tokens > window:
        raise ContextWindowExceeded(
            f"{input_tokens} input + {max_tokens} output tokens > {window} for {model}"
        )
