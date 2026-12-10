"""A tiny hand-made thesaurus: the local embedder's stand-in for meaning.

Real embedding models learn from billions of sentences that "vacation" and
"time off" mean the same thing. A hashing embedder can't learn anything, so
we tell it, for a few dozen concepts that matter in this corpus. Each group
maps every word (after stemming) or two-word phrase to one concept feature.

This is honest cheating, and it shows the limit of the approach: it only
knows the synonyms someone wrote down. Lesson 02 discusses what a real model
gives you instead.
"""

from ragservice.text import stem

GROUPS: dict[str, list[str]] = {
    "time-off": ["pto", "vacation", "holiday", "time off", "day off", "days off", "annual leave"],
    "money-back": ["refund", "money back", "repay"],
    "expense": ["expense", "expenses", "reimburse", "reimbursement", "claim", "receipt", "spend", "allowance"],
    "pay": ["salary", "payroll", "payslip", "wage", "paid", "paycheck"],
    "laptop": ["laptop", "computer", "macbook", "device", "machine"],
    "incident": ["incident", "outage", "downtime", "sev1", "sev2", "emergency"],
    "slow": ["latency", "slow", "slowness", "sluggish", "p99", "lag"],
    "failure": ["error", "errors", "failure", "fail", "failing", "5xx", "broken"],
    "dispute": ["dispute", "chargeback", "chargebacks"],
    "on-call": ["on-call", "pager", "page", "paged", "pagerduty", "rotation"],
    "deploy": ["deploy", "deployment", "release", "rollout", "ship"],
    "rollback": ["rollback", "roll back", "revert", "undo"],
    "secret": ["secret", "password", "credential", "key", "token"],
    "security-key": ["yubikey", "security key", "hardware key", "2fa", "two-factor"],
    "certificate": ["certificate", "cert", "tls", "mtls", "ssl"],
    "database": ["database", "postgres", "postgresql", "rds", "db"],
    "payout": ["payout", "settlement", "transfer to bank"],
    "travel": ["travel", "trip", "flight", "hotel", "travelling", "traveling"],
    "food": ["meal", "meals", "food", "lunch", "dinner"],
    # Added in lesson 07 to fix eval question dev-37 ("a beer with dinner"
    # never matched "Alcohol is not reimbursed"). It didn't fix it: see the
    # lesson for why.
    "alcohol": ["alcohol", "beer", "wine", "drinks", "cocktail"],
    "learning": ["learning", "training", "course", "conference", "education"],
    "parent": ["parental", "maternity", "paternity", "baby", "adoption"],
    "sick": ["sick", "ill", "illness", "medical"],
    "remote": ["remote", "home office", "work from home", "wfh", "hybrid"],
    "quit": ["resign", "resignation", "offboarding", "notice period", "last day"],
    "rate-limit": ["rate limit", "throttle", "throttling", "429", "too many requests"],
    "phishing": ["phishing", "suspicious email", "scam"],
    "review": ["review", "feedback", "evaluation", "appraisal"],
    "promotion": ["promotion", "promoted", "level up", "career"],
    "insurance": ["insurance", "health", "dental", "benefits"],
    "office": ["office", "lisbon", "toronto", "building"],
}


def _norm(phrase: str) -> str:
    return " ".join(stem(w) for w in phrase.lower().split())


# stemmed word or phrase -> concept
CONCEPTS: dict[str, str] = {_norm(p): concept for concept, phrases in GROUPS.items() for p in phrases}
