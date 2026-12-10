"""Assignment 01: a cost meter. Run with: pytest --assignment a01"""

import pytest

from ragservice.llm import Completion, FakeLLM, Message, TextDelta, Usage
from ragservice.llm.meter import BudgetExceeded, CostMeter
from ragservice.llm.pricing import cost_usd
from ragservice.prompt import SYSTEM_PROMPT, render_source, render_user_message

DOC = "- **Meals while travelling:** up to **EUR 60 per day**, including tips."


def question(q: str = "What is the meal limit per day?") -> list[Message]:
    return [Message("user", render_user_message(q, [render_source(1, "Expenses", "e.md", DOC)]))]


class CountingFake(FakeLLM):
    """A fake that counts how often it's really called."""

    def __init__(self, model="claude-opus-5-5"):
        super().__init__(model)
        self.calls = 0

    def complete(self, system, messages, max_tokens):
        self.calls += 1
        return super().complete(system, messages, max_tokens)


def test_meter_is_a_provider_that_passes_calls_through():
    inner = FakeLLM()
    meter = CostMeter(inner)
    assert meter.model == inner.model and meter.name == inner.name
    assert meter.complete(SYSTEM_PROMPT, question(), 200) == inner.complete(SYSTEM_PROMPT, question(), 200)
    assert meter.count_tokens(SYSTEM_PROMPT, question()) == inner.count_tokens(SYSTEM_PROMPT, question())


def test_meter_adds_up_usage_and_cost():
    meter = CostMeter(FakeLLM())
    assert meter.calls == 0 and meter.usage == Usage(0, 0) and meter.spent_usd == 0
    a = meter.complete(SYSTEM_PROMPT, question(), 200)
    b = meter.complete(SYSTEM_PROMPT, question("Are taxis allowed?"), 200)
    assert meter.calls == 2
    assert meter.usage == a.usage + b.usage
    assert meter.spent_usd == pytest.approx(cost_usd("claude-opus-5-5", a.usage) + cost_usd("claude-opus-5-5", b.usage))


def test_cost_is_priced_by_the_model_that_answered():
    class Switching(FakeLLM):
        def complete(self, system, messages, max_tokens):
            c = super().complete(system, messages, max_tokens)
            return Completion(c.text, "claude-haiku-5-5", c.usage, c.stop_reason)

    meter = CostMeter(Switching())
    c = meter.complete(SYSTEM_PROMPT, question(), 200)
    assert meter.spent_usd == pytest.approx(cost_usd("claude-haiku-5-5", c.usage))
    assert meter.by_model() == {"claude-haiku-5-5": c.usage}


def test_usage_by_model():
    opus, haiku = CostMeter(FakeLLM("claude-opus-5-5")), FakeLLM("claude-haiku-5-5")
    a = opus.complete(SYSTEM_PROMPT, question(), 200)
    b = opus.complete(SYSTEM_PROMPT, question(), 200)
    assert opus.by_model() == {"claude-opus-5-5": a.usage + b.usage}
    assert haiku  # a second meter shares nothing with the first
    assert CostMeter(haiku).by_model() == {}


def test_without_a_limit_there_is_nothing_remaining_to_report():
    assert CostMeter(FakeLLM()).remaining_usd is None


def test_the_worst_case_must_fit_in_the_budget_before_calling():
    inner = CountingFake()
    input_tokens = inner.count_tokens(SYSTEM_PROMPT, question())
    worst_case = cost_usd("claude-opus-5-5", Usage(input_tokens, 1000))

    # Exactly enough for the worst case: allowed.
    meter = CostMeter(inner, limit_usd=worst_case)
    meter.complete(SYSTEM_PROMPT, question(), 1000)
    assert inner.calls == 1
    assert meter.remaining_usd == pytest.approx(worst_case - meter.spent_usd)

    # A fraction of a cent short: refused, and the provider is never called.
    inner2 = CountingFake()
    meter2 = CostMeter(inner2, limit_usd=worst_case - 0.000001)
    with pytest.raises(BudgetExceeded):
        meter2.complete(SYSTEM_PROMPT, question(), 1000)
    assert inner2.calls == 0 and meter2.calls == 0 and meter2.spent_usd == 0


def test_budget_is_checked_against_what_was_already_spent():
    inner = CountingFake()
    worst = cost_usd("claude-opus-5-5", Usage(inner.count_tokens(SYSTEM_PROMPT, question()), 1000))
    actual = cost_usd("claude-opus-5-5", FakeLLM().complete(SYSTEM_PROMPT, question(), 1000).usage)
    assert actual < worst / 2
    # Room for one call's real cost plus a second call's worst case, minus a
    # hair. The first call fits; after it, the second call's *real* cost would
    # still fit, but its worst case doesn't, so the meter refuses.
    meter = CostMeter(inner, limit_usd=actual + worst - 0.000001)
    meter.complete(SYSTEM_PROMPT, question(), 1000)
    assert meter.spent_usd == pytest.approx(actual)
    with pytest.raises(BudgetExceeded):
        meter.complete(SYSTEM_PROMPT, question(), 1000)
    assert inner.calls == 1 and meter.calls == 1


def test_streaming_is_metered_too():
    meter = CostMeter(FakeLLM())
    events = list(meter.stream(SYSTEM_PROMPT, question(), 200))
    assert isinstance(events[0], TextDelta) and isinstance(events[-1], Completion)
    assert meter.calls == 1 and meter.usage == events[-1].usage


def test_streaming_checks_the_budget_before_the_first_piece():
    meter = CostMeter(FakeLLM(), limit_usd=0.0)
    stream = meter.stream(SYSTEM_PROMPT, question(), 200)
    with pytest.raises(BudgetExceeded):
        next(iter(stream))
    assert meter.calls == 0


def test_budget_exceeded_says_how_much():
    with pytest.raises(BudgetExceeded, match=r"\$"):
        CostMeter(FakeLLM(), limit_usd=0.0).complete(SYSTEM_PROMPT, question(), 200)
