"""Assignment 06: write your own eval questions. Run with: pytest --assignment a06"""

import pytest

from ragservice.corpus import load_corpus
from ragservice.evals.dataset import load_eval_set, normalize, validate

from conftest import ROOT

MINE = ROOT / "eval" / "mine.jsonl"
DEV = ROOT / "eval" / "dev.jsonl"


@pytest.fixture(scope="module")
def mine():
    assert MINE.exists(), "create eval/mine.jsonl"
    return load_eval_set(MINE)


def test_the_set_is_valid(mine):
    assert validate(mine, load_corpus()) == []


def test_size_and_ids(mine):
    assert len(mine) >= 12
    assert all(i.id.startswith("mine-") for i in mine)


def test_variety(mine):
    categories = {i.category for i in mine}
    assert len(categories - {"unanswerable"}) >= 4, categories
    assert sum(not i.answerable for i in mine) >= 2
    assert sum(i.category == "paraphrase" for i in mine) >= 2
    assert sum(i.category == "identifier" for i in mine) >= 1


def test_spread_over_the_corpus(mine):
    sources = {s for i in mine for ev in i.evidence for s in ev.sources}
    assert len(sources) >= 8
    folders = {s.split("/")[0] for s in sources}
    assert len(folders) >= 4, folders


def test_at_least_one_question_needs_two_facts(mine):
    assert any(len(i.evidence) >= 2 for i in mine)


def test_new_questions_not_copies_of_the_dev_set(mine):
    dev = load_eval_set(DEV)
    dev_questions = {normalize(i.question) for i in dev}
    dev_quotes = {normalize(ev.quote) for i in dev for ev in i.evidence}
    assert not [i.id for i in mine if normalize(i.question) in dev_questions]
    new_quotes = [ev for i in mine for ev in i.evidence if normalize(ev.quote) not in dev_quotes]
    assert len(new_quotes) >= 8


def test_quotes_are_specific_enough(mine):
    """A quote like "30 days" appears all over the corpus and would credit
    chunks that don't actually answer the question."""
    texts = {d.source: normalize(d.title + " " + d.text) for d in load_corpus()}
    for i in mine:
        for ev in i.evidence:
            q = normalize(ev.quote)
            assert len(q) >= 8, (i.id, ev.quote)
            for s in ev.sources:
                assert texts[s].count(q) == 1, f"{i.id}: {ev.quote!r} appears more than once in {s}"
