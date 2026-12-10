"""Assignment 03: sentence chunks. Run with: pytest --assignment a03"""

import pytest

from ragservice.chunking import CHUNKERS, get_chunker, sentence_chunks
from ragservice.corpus import Document, load_corpus
from ragservice.llm.tokens import estimate_tokens
from ragservice.text import sentences

# Each sentence is exactly 40 characters: 10 estimated tokens.
S = [f"This is sentence number {i:02d}, forty chars." for i in range(8)]
DOC = Document("a.md", "A title", " ".join(S))


def test_sentences_are_never_split():
    assert all(len(s) == 40 for s in S)
    chunks = sentence_chunks(DOC, max_tokens=25, overlap_sentences=0)
    # Two sentences joined by a space are 81 characters: 21 tokens. Three are 122: 31.
    assert [c.text for c in chunks] == [f"{S[i]} {S[i + 1]}" for i in (0, 2, 4, 6)]


def test_consecutive_chunks_share_the_overlap():
    chunks = sentence_chunks(DOC, max_tokens=31, overlap_sentences=1)
    assert [c.text for c in chunks] == [
        " ".join(S[0:3]),
        " ".join(S[2:5]),
        " ".join(S[4:7]),
        " ".join(S[6:8]),
    ]


def test_an_overlap_of_two_sentences():
    chunks = sentence_chunks(DOC, max_tokens=41, overlap_sentences=2)  # four sentences fit
    assert [c.text for c in chunks] == [" ".join(S[0:4]), " ".join(S[2:6]), " ".join(S[4:8])]


def test_chunk_fields():
    chunks = sentence_chunks(DOC, max_tokens=25, overlap_sentences=0)
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]
    assert all(c.source == "a.md" and c.title == "A title" and c.heading == "" for c in chunks)
    assert all(c.token_count == estimate_tokens(c.text) for c in chunks)


def test_a_sentence_longer_than_the_limit_is_its_own_chunk():
    long = "This one sentence goes on and on and on for far more than the limit allows."
    doc = Document("a.md", "A", f"{S[0]} {long} {S[1]}")
    chunks = sentence_chunks(doc, max_tokens=12, overlap_sentences=1)
    assert [c.text for c in chunks] == [S[0], long, S[1]]


def test_overlap_never_stops_progress():
    # Every chunk holds one sentence, so an overlap of 1 can't be honoured
    # without repeating the same chunk forever.
    chunks = sentence_chunks(DOC, max_tokens=10, overlap_sentences=1)
    assert [c.text for c in chunks] == S


def test_markdown_is_split_into_clean_sentences():
    doc = Document("a.md", "A", "## Limits\n\n- **Meals:** EUR 60 per day.\n- Taxis after 21:00.\n")
    (chunk,) = sentence_chunks(doc, max_tokens=100, overlap_sentences=0)
    assert chunk.text == "Limits Meals: EUR 60 per day. Taxis after 21:00."


def test_bad_input():
    assert sentence_chunks(Document("a.md", "A", ""), max_tokens=50) == []
    with pytest.raises(ValueError):
        sentence_chunks(DOC, max_tokens=50, overlap_sentences=-1)


def test_defaults_and_registration():
    assert "sentences" in CHUNKERS
    chunks = get_chunker("sentences")(DOC)
    assert chunks == sentence_chunks(DOC, max_tokens=120, overlap_sentences=1)


def test_on_the_corpus():
    docs = load_corpus()
    for doc in docs[:20]:
        chunks = sentence_chunks(doc, max_tokens=120, overlap_sentences=1)
        assert chunks, doc.source
        joined = " ".join(c.text for c in chunks)
        for s in sentences(doc.text):
            assert s in joined, (doc.source, s)
