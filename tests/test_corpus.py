"""The corpus loads, and every document has what the rest of the course
relies on: a unique source, a title and a body."""

import pytest

from ragservice.corpus import CorpusError, load_corpus, parse_front_matter


def test_front_matter_is_parsed():
    meta, body = parse_front_matter("---\ntitle: Hello\ntags: [a, b]\n---\n# Hello\nBody\n")
    assert meta == {"title": "Hello", "tags": ["a", "b"]}
    assert body == "# Hello\nBody\n"


def test_no_front_matter_means_no_metadata():
    assert parse_front_matter("# Just text\n") == ({}, "# Just text\n")


def test_unterminated_front_matter_is_an_error():
    with pytest.raises(CorpusError):
        parse_front_matter("---\ntitle: oops\n# body\n")


def test_the_corpus_loads():
    docs = load_corpus()
    assert len(docs) == 81
    sources = [d.source for d in docs]
    assert sources == sorted(sources), "documents come back in a stable order"
    assert len(set(sources)) == len(sources)
    for d in docs:
        assert d.title and d.text.strip(), d.source
        assert not d.text.startswith("---"), "front matter is stripped"


def test_superseded_documents_point_at_their_replacement():
    docs = {d.source: d for d in load_corpus()}
    old = docs["handbook/expenses-2025.md"]
    assert old.metadata["superseded_by"] == "handbook/expenses.md"
    assert "superseded_by" not in docs["handbook/expenses.md"].metadata
