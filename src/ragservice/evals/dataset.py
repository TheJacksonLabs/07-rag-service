"""Eval sets: questions with labelled evidence and expected answer facts.

One question per line of JSON (JSONL), so a diff shows exactly which
questions changed:

    {"id": "dev-03", "category": "superseded",
     "question": "What is the meal limit per day on a business trip?",
     "evidence": [{"sources": ["handbook/expenses.md"], "quote": "eur 60 per day"}],
     "answer": ["EUR 60"], "answerable": true}

Evidence is labelled by **document and quote**, not by chunk ID. Chunk IDs
change whenever the chunker or the document does; a quote doesn't. A
retrieved chunk counts as evidence if it comes from one of the listed
sources and contains the quote. Several sources mean "any of these":
the same fact really is in two documents.

Each evidence item is a fact the answer needs; a question with two items
needs both (recall counts how many were found).
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from ragservice.corpus import Document

CATEGORIES = {"lookup", "paraphrase", "identifier", "table", "deep", "postmortem", "superseded", "unanswerable"}


@dataclass(frozen=True)
class Evidence:
    sources: tuple[str, ...]
    quote: str


@dataclass(frozen=True)
class EvalItem:
    id: str
    category: str
    question: str
    evidence: tuple[Evidence, ...]
    answer: tuple[str, ...]  # facts a correct answer contains (case-insensitive)
    answerable: bool


def normalize(text: str) -> str:
    """Lowercase, drop Markdown emphasis and code marks, table pipes and
    extra whitespace, so a quote matches however the text was formatted or
    chunked."""
    text = re.sub(r"[*`]", "", text.lower()).replace("|", " ")
    return re.sub(r"\s+", " ", text).strip()


def load_eval_set(path: Path | str) -> list[EvalItem]:
    items = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            items.append(
                EvalItem(
                    id=raw["id"],
                    category=raw["category"],
                    question=raw["question"],
                    evidence=tuple(Evidence(tuple(e["sources"]), e["quote"]) for e in raw["evidence"]),
                    answer=tuple(raw["answer"]),
                    answerable=raw["answerable"],
                )
            )
        except (KeyError, TypeError, json.JSONDecodeError) as e:
            raise ValueError(f"{path}:{n}: bad eval item ({e})") from e
    return items


def validate(items: list[EvalItem], docs: list[Document]) -> list[str]:
    """Everything wrong with an eval set, as readable messages. An eval set
    with a typo in a quote silently scores every system zero on that
    question, so check the labels as strictly as the code."""
    errors = []
    texts = {d.source: normalize(d.title + " " + d.text) for d in docs}
    seen: set[str] = set()
    for item in items:
        where = f"{item.id}:"
        if item.id in seen:
            errors.append(f"{where} duplicate id")
        seen.add(item.id)
        if item.category not in CATEGORIES:
            errors.append(f"{where} unknown category {item.category!r}")
        if not item.question.strip().endswith("?"):
            errors.append(f"{where} a question should end with '?'")
        if item.answerable != bool(item.evidence):
            errors.append(f"{where} answerable questions need evidence; unanswerable ones have none")
        if item.answerable and not item.answer:
            errors.append(f"{where} answerable questions need at least one answer fact")
        if (item.category == "unanswerable") == item.answerable:
            errors.append(f"{where} category 'unanswerable' must match answerable=false")
        for ev in item.evidence:
            for source in ev.sources:
                if source not in texts:
                    errors.append(f"{where} unknown source {source}")
                elif normalize(ev.quote) not in texts[source]:
                    errors.append(f"{where} quote {ev.quote!r} not found in {source}")
            if normalize(ev.quote) in normalize(item.question):
                errors.append(f"{where} the question contains its own evidence quote {ev.quote!r} (leakage)")
        for fact in item.answer:
            if item.evidence and not any(
                normalize(fact) in texts.get(s, "") for ev in item.evidence for s in ev.sources
            ):
                errors.append(f"{where} answer fact {fact!r} is not in any evidence document")
    return errors
