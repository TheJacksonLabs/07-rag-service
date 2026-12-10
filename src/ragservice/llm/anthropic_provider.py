"""Claude, through the official Anthropic SDK.

This is the only file in the service that imports `anthropic`. Everything
else sees an LLMProvider.

Credentials: the client finds them itself, in this order: ANTHROPIC_API_KEY,
ANTHROPIC_AUTH_TOKEN, or a profile saved by `ant auth login`. Never put a key
in code or in a committed file.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import anthropic

from ragservice.llm.base import Completion, LLMError, Message, TextDelta, Usage

# If a safety classifier declines a request, the API can re-run it on a
# fallback model inside the same call instead of returning a refusal. The
# "default" form picks the fallback model by the kind of refusal, so there's
# no model list to maintain. It's a beta feature, hence the beta endpoint.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@contextmanager
def _translate_errors():
    """SDK exceptions become the service's own LLMError, so no other file
    needs to know the SDK's exception classes. By the time one gets here,
    the SDK has already retried what was worth retrying."""
    try:
        yield
    except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
        # Unreachable, timed out, rate limited (429), overloaded (529) or
        # a server error (5xx): the request was fine, try again later.
        raise LLMError(f"Claude is unavailable right now: {e}", retryable=True) from e
    except anthropic.APIStatusError as e:
        # 400, 401, 403, 404, 413...: retrying the same request won't help.
        # Usually a configuration problem (key, model name) or a bug.
        raise LLMError(f"Claude rejected the request ({e.status_code}): {e}", retryable=False) from e


class AnthropicLLM:
    name = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "low", client=None):
        if client is None:
            # Retries with backoff on 429 and 5xx are built in (2 by default):
            # no retry loop needed here.
            client = anthropic.Anthropic(timeout=60.0)
        self.client = client
        self.model = model
        # How hard the model thinks before answering. Answering from a few
        # retrieved paragraphs is easy work, so "low" is the default: fewer
        # thinking tokens, which are billed as output tokens. Raise it only
        # if your eval shows it helps.
        self.effort = effort

    def _params(self, system: str, messages: list[Message], max_tokens: int) -> dict:
        params = {
            "model": self.model,
            # With thinking on (always, on current models), max_tokens caps
            # thinking *and* answer together.
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "output_config": {"effort": self.effort},
        }
        # Haiku has no server-side fallback: don't ask for one.
        if not self.model.startswith("claude-haiku"):
            params |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        return params

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion:
        with _translate_errors():
            response = self.client.beta.messages.create(**self._params(system, messages, max_tokens))
        return self._completion(response)

    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]:
        with _translate_errors():
            with self.client.beta.messages.stream(**self._params(system, messages, max_tokens)) as stream:
                for text in stream.text_stream:
                    yield TextDelta(text)
                response = stream.get_final_message()
        yield self._completion(response)

    def count_tokens(self, system: str, messages: list[Message]) -> int:
        with _translate_errors():
            result = self.client.messages.count_tokens(
                model=self.model,
                system=system,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        return result.input_tokens

    @staticmethod
    def _completion(response) -> Completion:
        # The response is a list of content blocks; with thinking on, some
        # are "thinking" blocks. Only "text" blocks are the answer.
        text = "".join(block.text for block in response.content if block.type == "text")
        stop_reason = response.stop_reason
        if stop_reason == "refusal":
            text = ""  # never show a partial answer the classifier stopped
        elif stop_reason not in ("end_turn", "max_tokens"):
            stop_reason = "end_turn"
        return Completion(
            text=text,
            # With a fallback, the model that answered may not be the one asked.
            model=response.model,
            usage=_billed_usage(response.usage),
            stop_reason=stop_reason,
        )


def _billed_usage(usage) -> Usage:
    """The tokens to pay for.

    Normally that's the top-level usage. After a fallback, though, the
    top-level usage covers only the attempt that produced the answer; the
    attempt that was declined (possibly after some output) is listed
    separately in `usage.iterations`, and can be billed too. So when a
    fallback happened, add up every attempt. The Completion carries one
    model, the one that answered, so all of it is priced as that model:
    the fallback models cost at least as much per token as the ones they
    stand in for, so the ledger errs on the side of too much, never too
    little."""
    iterations = getattr(usage, "iterations", None) or []
    if any(it.type == "fallback_message" for it in iterations):
        attempts = [it for it in iterations if it.type in ("message", "fallback_message")]
    else:
        attempts = [usage]
    total = Usage(0, 0)
    for a in attempts:
        total = total + Usage(
            input_tokens=a.input_tokens,
            output_tokens=a.output_tokens,
            cache_read_input_tokens=a.cache_read_input_tokens or 0,
            cache_creation_input_tokens=a.cache_creation_input_tokens or 0,
        )
    return total
