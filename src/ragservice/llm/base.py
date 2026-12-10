"""What every LLM provider looks like to the rest of the service.

The rest of the code never imports the Anthropic SDK. It talks to an
LLMProvider, and the provider translates. That one seam lets tests use a
fake, lets you switch models with an environment variable, and keeps the
vendor's types out of your domain code.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    """Tokens are what you pay for. Input and output are priced differently
    (output costs five times more on Claude models), and tokens read from or
    written to the prompt cache have their own prices (lesson 09)."""

    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_input_tokens + other.cache_read_input_tokens,
            self.cache_creation_input_tokens + other.cache_creation_input_tokens,
        )


# Why the model stopped. "end_turn": it finished. "max_tokens": it hit your
# limit mid-answer, so the text is truncated. "refusal": a safety classifier
# declined the request, so there is no usable answer.
StopReason = Literal["end_turn", "max_tokens", "refusal"]


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    usage: Usage
    stop_reason: StopReason


@dataclass(frozen=True)
class TextDelta:
    """One piece of a streamed answer."""

    text: str


class LLMProvider(Protocol):
    model: str

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion:
        """Send one request and wait for the whole answer."""
        ...

    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]:
        """Yield the answer as it is generated: TextDelta pieces, then one
        final Completion with the usage."""
        ...

    def count_tokens(self, system: str, messages: list[Message]) -> int:
        """How many input tokens this request would cost."""
        ...


class ContextWindowExceeded(Exception):
    pass


class LLMError(Exception):
    """The provider failed to answer. `retryable` says whether the same
    request might work later (rate limited, overloaded, unreachable) or
    never will (bad key, unknown model, invalid request)."""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable
