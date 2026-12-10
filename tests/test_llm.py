"""The provider interface, token estimates, pricing, the fake and the
Anthropic adapter. Nothing here touches the network."""

from types import SimpleNamespace

import pytest

from ragservice.config import Settings
from ragservice.llm import Completion, ContextWindowExceeded, FakeLLM, Message, TextDelta, Usage, make_llm
from ragservice.llm.anthropic_provider import FALLBACK_BETA, AnthropicLLM
from ragservice.llm.pricing import check_fits, cost_usd
from ragservice.llm.tokens import estimate_request_tokens, estimate_tokens
from ragservice.prompt import REFUSAL, SYSTEM_PROMPT, render_source, render_user_message

EXPENSES = """## Limits

- **Meals while travelling:** up to **EUR 60 per day**, including tips.
- **Taxis:** allowed after 21:00.
"""
LEAVE = "Non-birthing parents get **16 weeks** of parental leave at full pay."


def ask(question: str, *texts: str) -> list[Message]:
    sources = [render_source(i, f"Doc {i}", f"doc{i}.md", t) for i, t in enumerate(texts, start=1)]
    return [Message("user", render_user_message(question, sources))]


# --- tokens and cost -------------------------------------------------------


def test_token_estimate_is_about_four_characters_per_token():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2
    assert estimate_tokens("x" * 4000) == 1000


def test_request_estimate_counts_system_and_every_message():
    assert estimate_request_tokens("x" * 40, ["y" * 8, "z" * 4]) == 10 + (2 + 3) + (1 + 3)


def test_cost_uses_separate_input_and_output_prices():
    # Opus: $4 per million input tokens, $20 per million output tokens.
    assert cost_usd("claude-opus-5-5", Usage(1_000, 500)) == pytest.approx(0.004 + 0.010)
    # Haiku is forty times cheaper.
    assert cost_usd("claude-haiku-5-5", Usage(1_000, 500)) == pytest.approx(0.0001 + 0.00025)


def test_cache_tokens_have_their_own_prices():
    usage = Usage(input_tokens=0, output_tokens=0, cache_read_input_tokens=1_000_000, cache_creation_input_tokens=1_000_000)
    assert cost_usd("claude-opus-5-5", usage) == pytest.approx(0.20 + 5.00)


def test_unknown_model_has_no_price():
    with pytest.raises(ValueError):
        cost_usd("gpt-imaginary", Usage(1, 1))


def test_requests_must_fit_the_context_window():
    check_fits("claude-opus-5-5", 990_000, 10_000)
    with pytest.raises(ContextWindowExceeded):
        check_fits("claude-opus-5-5", 990_001, 10_000)


def test_usages_add_up():
    assert Usage(1, 2, 3, 4) + Usage(10, 20, 30, 40) == Usage(11, 22, 33, 44)


# --- the fake ---------------------------------------------------------------


def test_fake_answers_from_the_sources_and_cites_them():
    result = FakeLLM().complete(SYSTEM_PROMPT, ask("What is the meal limit per day?", LEAVE, EXPENSES), 200)
    assert result.text == "Meals while travelling: up to EUR 60 per day, including tips. [2]"
    assert result.stop_reason == "end_turn"


def test_fake_refuses_without_sources_or_when_they_dont_say():
    llm = FakeLLM()
    assert llm.complete(SYSTEM_PROMPT, ask("What is the meal limit?"), 200).text == REFUSAL
    assert llm.complete(SYSTEM_PROMPT, ask("Which bank holds the company pension fund?", EXPENSES), 200).text == REFUSAL


def test_fake_is_deterministic():
    messages = ask("How long is parental leave for non-birthing parents?", EXPENSES, LEAVE)
    answers = {FakeLLM().complete(SYSTEM_PROMPT, messages, 200).text for _ in range(5)}
    assert answers == {"Non-birthing parents get 16 weeks of parental leave at full pay. [2]"}


def test_fake_reports_usage_and_prices_as_the_model_it_replaces():
    messages = ask("What is the meal limit per day?", EXPENSES)
    result = FakeLLM(model="claude-haiku-5-5").complete(SYSTEM_PROMPT, messages, 200)
    assert result.model == "claude-haiku-5-5"
    assert result.usage.input_tokens == estimate_request_tokens(SYSTEM_PROMPT, [messages[0].content])
    assert result.usage.output_tokens == estimate_tokens(result.text)


def test_fake_stops_at_max_tokens():
    result = FakeLLM().complete(SYSTEM_PROMPT, ask("What is the meal limit per day?", EXPENSES), 3)
    assert result.stop_reason == "max_tokens"
    assert len(result.text) == 12


def test_streaming_yields_pieces_then_the_completion():
    llm = FakeLLM()
    messages = ask("What is the meal limit per day?", EXPENSES)
    events = list(llm.stream(SYSTEM_PROMPT, messages, 200))
    *deltas, final = events
    assert len(deltas) > 3 and all(isinstance(d, TextDelta) for d in deltas)
    assert isinstance(final, Completion)
    assert "".join(d.text for d in deltas) == final.text == llm.complete(SYSTEM_PROMPT, messages, 200).text


# --- the Anthropic adapter, against a stub client ---------------------------


def api_message(text="Up to EUR 60 per day [1].", stop_reason="end_turn", model="claude-opus-5-5"):
    """Shaped like the SDK's response object (only the fields we read)."""
    return SimpleNamespace(
        model=model,
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=812, output_tokens=40, cache_read_input_tokens=None, cache_creation_input_tokens=0),
    )


class StubMessages:
    def __init__(self, response):
        self.response, self.calls = response, []

    def create(self, **params):
        self.calls.append(params)
        return self.response


def stub_client(response):
    messages = StubMessages(response)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def test_anthropic_request_shape():
    client, messages = stub_client(api_message())
    llm = AnthropicLLM(model="claude-opus-5-5", effort="low", client=client)
    llm.complete("be brief", [Message("user", "hi")], 1024)
    (params,) = messages.calls
    assert params["model"] == "claude-opus-5-5"
    assert params["max_tokens"] == 1024
    assert params["system"] == "be brief"
    assert params["messages"] == [{"role": "user", "content": "hi"}]
    assert params["output_config"] == {"effort": "low"}
    assert params["betas"] == [FALLBACK_BETA] and params["fallbacks"] == "default"
    # Removed parameters on current models: sending them is a 400.
    assert "temperature" not in params and "thinking" not in params


def test_anthropic_response_becomes_a_completion():
    client, _ = stub_client(api_message())
    result = AnthropicLLM(client=client).complete("s", [Message("user", "q")], 100)
    assert result == Completion("Up to EUR 60 per day [1].", "claude-opus-5-5", Usage(812, 40, 0, 0), "end_turn")


def test_anthropic_refusal_has_no_text():
    client, _ = stub_client(api_message(text="partial", stop_reason="refusal"))
    result = AnthropicLLM(client=client).complete("s", [Message("user", "q")], 100)
    assert result.stop_reason == "refusal" and result.text == ""


# --- choosing a provider ----------------------------------------------------


def test_without_a_key_the_fake_is_used(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(make_llm(Settings()), FakeLLM)


def test_with_a_key_claude_is_used(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")
    llm = make_llm(Settings(llm_model="claude-sonnet-5-5"))
    assert isinstance(llm, AnthropicLLM) and llm.model == "claude-sonnet-5-5"
    # An explicit choice wins over the environment.
    assert isinstance(make_llm(Settings(llm_provider="fake")), FakeLLM)


def test_unknown_provider_is_an_error():
    with pytest.raises(ValueError):
        make_llm(Settings(llm_provider="carrier-pigeon"))
