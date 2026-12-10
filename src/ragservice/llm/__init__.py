"""LLM providers behind one interface. See base.py."""

import os

from ragservice.config import Settings
from ragservice.llm.base import Completion, ContextWindowExceeded, LLMError, LLMProvider, Message, TextDelta, Usage
from ragservice.llm.fake import FakeLLM

__all__ = [
    "RecordingLLM",
    "Completion",
    "ContextWindowExceeded",
    "FakeLLM",
    "LLMError",
    "LLMProvider",
    "Message",
    "TextDelta",
    "Usage",
    "make_llm",
]


def make_llm(settings: Settings) -> LLMProvider:
    """The configured provider. The decision is made once, at startup."""
    provider = settings.llm_provider
    if provider == "auto":
        provider = "anthropic" if os.environ.get("ANTHROPIC_API_KEY") else "fake"
    if provider == "fake":
        return FakeLLM(model=settings.llm_model)
    if provider == "anthropic":
        from ragservice.llm.anthropic_provider import AnthropicLLM

        return AnthropicLLM(model=settings.llm_model, effort=settings.llm_effort)
    raise ValueError(f"unknown LLM provider {provider!r} (want auto, fake or anthropic)")


class RecordingLLM:
    """Wraps a provider and hands every completion to a callback, for the
    cost ledger (lesson 09). Streams are recorded when their final
    Completion passes through."""

    def __init__(self, inner: LLMProvider, record):
        self.inner, self.record = inner, record

    @property
    def model(self) -> str:
        return self.inner.model

    @property
    def name(self) -> str:
        return self.inner.name

    def complete(self, system, messages, max_tokens):
        completion = self.inner.complete(system, messages, max_tokens)
        self.record(completion)
        return completion

    def stream(self, system, messages, max_tokens):
        for event in self.inner.stream(system, messages, max_tokens):
            if isinstance(event, Completion):
                self.record(event)
            yield event

    def count_tokens(self, system, messages):
        return self.inner.count_tokens(system, messages)
