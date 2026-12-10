"""Is variant B really better than A, or did it get lucky? (assignment 07)

The sign test compares two runs question by question: B *wins* a question
if it scores higher there, *loses* if lower, ties otherwise. If B were no
better than A, wins and losses would be equally likely, like coin flips.
The p-value is the probability of a split at least this lopsided from fair
coins: small means "unlikely to be luck".

It ignores how much B won by, which makes it weak but honest: it can't be
fooled by one question with a huge difference.
"""

from dataclasses import dataclass
from math import comb

from ragservice.evals.runner import RunResult


@dataclass(frozen=True)
class SignTest:
    wins: int  # questions where b beat a
    losses: int
    ties: int
    p_value: float

    def significant(self, alpha: float = 0.05) -> bool:
        return self.p_value < alpha


def sign_test(a: RunResult, b: RunResult, metric: str = "recall") -> SignTest:
    a_scores = {s.item_id: getattr(s, metric) for s in a.scores}
    b_scores = {s.item_id: getattr(s, metric) for s in b.scores}
    if set(a_scores) != set(b_scores):
        raise ValueError("the runs must score the same questions")
    wins = sum(b_scores[q] > a_scores[q] for q in a_scores)
    losses = sum(b_scores[q] < a_scores[q] for q in a_scores)
    ties = len(a_scores) - wins - losses
    n = wins + losses
    if n == 0:
        return SignTest(wins, losses, ties, 1.0)
    # Exact two-sided binomial test with p = 1/2. Integers all the way
    # (comb) until the final division, so large n doesn't overflow floats.
    tail = sum(comb(n, i) for i in range(min(wins, losses) + 1))
    p = min(1.0, 2 * tail / 2**n)
    return SignTest(wins, losses, ties, p)
