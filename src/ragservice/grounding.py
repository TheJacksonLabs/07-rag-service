"""Checking that an answer says only what its citations support (assignment 08).

A cheap, deterministic check you can run on every answer in production:
each sentence must cite a source that exists, and most of its words must
appear in the sources it cites. It can't understand paraphrase or
negation ("not reimbursed" vs "reimbursed" share every word), so treat a
pass as "no obvious problem", not as proof. Its value is catching the
obvious problems on every request, for free.
"""

from dataclasses import dataclass
from typing import Literal

from ragservice.answer import CITATION, is_refusal
from ragservice.text import sentences, terms


@dataclass(frozen=True)
class Issue:
    kind: Literal["uncited", "invalid_citation", "unsupported"]
    sentence: str


def check_grounding(answer: str, sources: list[str], min_support: float = 0.5) -> list[Issue]:
    if not answer.strip() or is_refusal(answer):
        return []
    issues = []
    for sentence in sentences(answer):
        cited = [int(n) for group in CITATION.findall(sentence) for n in group.split(",")]
        words = set(terms(CITATION.sub(" ", sentence)))
        if not words:
            continue  # a citation on its own line, or punctuation
        if any(not 1 <= n <= len(sources) for n in cited):
            issues.append(Issue("invalid_citation", sentence))
        elif not cited:
            issues.append(Issue("uncited", sentence))
        else:
            supported = set()
            for n in set(cited):
                supported |= set(terms(sources[n - 1]))
            if len(words & supported) / len(words) < min_support:
                issues.append(Issue("unsupported", sentence))
    return issues


__all__ = ["Issue", "check_grounding"]
