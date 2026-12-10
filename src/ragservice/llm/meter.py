"""A cost meter: an LLMProvider that wraps another one and keeps the bill.

It's the decorator pattern: the meter looks exactly like a provider, so the
rest of the code doesn't know it's there. Before every call it checks the
worst case (every input token, plus max_tokens of output) against what's
left of the budget, so a request that *could* overspend is never sent.
"""

from collections import defaultdict
from collections.abc import Iterator

from ragservice.llm.base import Completion, LLMProvider, Message, TextDelta, Usage
from ragservice.llm.pricing import cost_usd


class BudgetExceeded(Exception):
    pass


class CostMeter:
    def __init__(self, inner: LLMProvider, limit_usd: float | None = None):
        self.inner = inner
        self.limit_usd = limit_usd
        self.calls = 0
        self.spent_usd = 0.0
        self._by_model: dict[str, Usage] = defaultdict(lambda: Usage(0, 0))

    @property
    def model(self) -> str:
        return self.inner.model

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def usage(self) -> Usage:
        total = Usage(0, 0)
        for u in self._by_model.values():
            total = total + u
        return total

    @property
    def remaining_usd(self) -> float | None:
        return None if self.limit_usd is None else self.limit_usd - self.spent_usd

    def by_model(self) -> dict[str, Usage]:
        return dict(self._by_model)

    def count_tokens(self, system: str, messages: list[Message]) -> int:
        return self.inner.count_tokens(system, messages)

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion:
        self._check(system, messages, max_tokens)
        return self._record(self.inner.complete(system, messages, max_tokens))

    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]:
        # A generator's body only runs on the first next(), which is exactly
        # when the check must happen: before the first piece.
        self._check(system, messages, max_tokens)
        for event in self.inner.stream(system, messages, max_tokens):
            if isinstance(event, Completion):
                self._record(event)
            yield event

    def _check(self, system: str, messages: list[Message], max_tokens: int) -> None:
        if self.limit_usd is None:
            return
        worst = cost_usd(self.model, Usage(self.count_tokens(system, messages), max_tokens))
        if self.spent_usd + worst > self.limit_usd:
            raise BudgetExceeded(
                f"worst case ${worst:.6f} with ${self.spent_usd:.6f} spent exceeds the ${self.limit_usd:.6f} limit"
            )

    def _record(self, completion: Completion) -> Completion:
        self.calls += 1
        self._by_model[completion.model] = self._by_model[completion.model] + completion.usage
        self.spent_usd += cost_usd(completion.model, completion.usage)
        return completion
