"""LLM providers behind one interface. See base.py."""

import os

from ragservice.config import Settings
from ragservice.llm.base import Completion, ContextWindowExceeded, LLMProvider, Message, TextDelta, Usage
from ragservice.llm.fake import FakeLLM

__all__ = [
    "Completion",
    "ContextWindowExceeded",
    "FakeLLM",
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
