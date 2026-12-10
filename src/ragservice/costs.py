"""The cost ledger and the daily budget.

Every LLM call that costs money is recorded in llm_calls, with its token
counts and price. The budget check reads the ledger: before calling the
LLM, the *worst case* of this call (every input token, plus max_tokens of
output, as in assignment 01) must fit in what's left of today's budget.

Known gap: two requests checked at the same moment can both pass and
together overspend by up to one request's worst case. For a daily budget
that's acceptable; for a hard limit you'd reserve the worst case in the
ledger first (in a transaction holding a lock), and settle it afterwards.
"""

from dataclasses import dataclass
from decimal import Decimal

from ragservice.llm import Completion, Usage
from ragservice.llm.pricing import cost_usd


class BudgetExceeded(Exception):
    pass


def record_call(conn, purpose: str, completion: Completion) -> float:
    cost = cost_usd(completion.model, completion.usage)
    u = completion.usage
    conn.execute(
        """
        INSERT INTO llm_calls (purpose, model, input_tokens, output_tokens, cache_read_input_tokens,
                               cache_creation_input_tokens, cost_usd)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (purpose, completion.model, u.input_tokens, u.output_tokens, u.cache_read_input_tokens,
         u.cache_creation_input_tokens, cost),
    )
    return cost


def spent_today(conn) -> float:
    row = conn.execute(
        "SELECT coalesce(sum(cost_usd), 0) AS spent FROM llm_calls WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"
    ).fetchone()
    return float(row["spent"])


def check_budget(conn, model: str, input_tokens: int, max_tokens: int, daily_budget_usd: float) -> None:
    worst = cost_usd(model, Usage(input_tokens, max_tokens))
    spent = spent_today(conn)
    if spent + worst > daily_budget_usd:
        raise BudgetExceeded(
            f"daily LLM budget of ${daily_budget_usd:.2f} reached (${spent:.4f} spent, this request could cost ${worst:.4f})"
        )


@dataclass(frozen=True)
class UsageReport:
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    answers: int
    exact_cache_hits: int
    semantic_cache_hits: int
    daily_budget_usd: float

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.daily_budget_usd - self.cost_usd)


def usage_today(conn, daily_budget_usd: float) -> UsageReport:
    calls = conn.execute(
        """
        SELECT count(*) AS n, coalesce(sum(input_tokens), 0) AS i, coalesce(sum(output_tokens), 0) AS o,
               coalesce(sum(cost_usd), 0) AS c
        FROM llm_calls WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        """
    ).fetchone()
    answers = conn.execute(
        """
        SELECT count(*) AS n, count(*) FILTER (WHERE cached = 'exact') AS exact,
               count(*) FILTER (WHERE cached = 'semantic') AS semantic
        FROM answer_log WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        """
    ).fetchone()
    return UsageReport(
        llm_calls=calls["n"],
        input_tokens=int(calls["i"]),
        output_tokens=int(calls["o"]),
        cost_usd=float(Decimal(calls["c"])),
        answers=answers["n"],
        exact_cache_hits=answers["exact"],
        semantic_cache_hits=answers["semantic"],
        daily_budget_usd=daily_budget_usd,
    )


def log_answer(conn, collection: str, question: str, cached: str | None, refused: bool, cost: float) -> None:
    conn.execute(
        "INSERT INTO answer_log (collection, question, cached, refused, cost_usd) VALUES (%s, %s, %s, %s, %s)",
        (collection, question, cached, refused, cost),
    )
