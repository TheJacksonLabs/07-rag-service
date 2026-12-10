"""Estimating token counts without calling anyone.

Models don't read characters or words; they read **tokens**, chunks of text
from a fixed vocabulary of tens of thousands of pieces. "Larkspur" might be
two tokens, "the" one, a long card number five. Every limit (context window,
max_tokens) and every price is in tokens.

The exact count depends on the model's tokenizer, and only the provider
knows it: for Claude, ask the count_tokens endpoint (AnthropicLLM does), or
read `usage` from the response. Don't use another vendor's tokenizer library
to count Claude tokens; it's simply a different vocabulary.

For budgeting before a call, a cheap estimate is often enough. For English
prose, about four characters per token is a well-known rule of thumb. It's
wrong for code, numbers and other languages, so treat it as an estimate and
leave headroom.
"""

import math

CHARS_PER_TOKEN = 4

# Each message carries a little structure (role markers, separators) that
# costs tokens even when the content is tiny.
TOKENS_PER_MESSAGE = 3


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def estimate_request_tokens(system: str, contents: list[str]) -> int:
    """Estimated input tokens for a request: the system prompt plus every
    message, each with a small fixed overhead."""
    return estimate_tokens(system) + sum(estimate_tokens(c) + TOKENS_PER_MESSAGE for c in contents)
