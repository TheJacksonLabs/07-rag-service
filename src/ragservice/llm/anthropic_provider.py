"""Claude, through the official Anthropic SDK.

This is the only file in the service that imports `anthropic`. Everything
else sees an LLMProvider.

Credentials: the client finds them itself, in this order: ANTHROPIC_API_KEY,
ANTHROPIC_AUTH_TOKEN, or a profile saved by `ant auth login`. Never put a key
in code or in a committed file.
"""

from collections.abc import Iterator

from ragservice.llm.base import Completion, Message, TextDelta, Usage

# If a safety classifier declines a request, the API can re-run it on a
# fallback model inside the same call instead of returning a refusal. The
# "default" form picks the fallback model by the kind of refusal, so there's
# no model list to maintain. It's a beta feature, hence the beta endpoint.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicLLM:
    name = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "low", client=None):
        if client is None:
            import anthropic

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
        return {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "output_config": {"effort": self.effort},
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion:
        response = self.client.beta.messages.create(**self._params(system, messages, max_tokens))
        return self._completion(response)

    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]:
        with self.client.beta.messages.stream(**self._params(system, messages, max_tokens)) as stream:
            for text in stream.text_stream:
                yield TextDelta(text)
            response = stream.get_final_message()
        yield self._completion(response)

    def count_tokens(self, system: str, messages: list[Message]) -> int:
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
        usage = response.usage
        return Completion(
            text=text,
            # With a fallback, the model that answered may not be the one asked.
            model=response.model,
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_input_tokens=usage.cache_read_input_tokens or 0,
                cache_creation_input_tokens=usage.cache_creation_input_tokens or 0,
            ),
            stop_reason=stop_reason,
        )
