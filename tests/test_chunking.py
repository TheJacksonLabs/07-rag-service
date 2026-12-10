"""Chunkers: what they cut, where, and what each chunk carries along."""

import pytest

from ragservice.chunking import Chunk, chunk_corpus, fixed_size, get_chunker, markdown_sections, whole_document
from ragservice.corpus import Document, load_corpus
from ragservice.llm.tokens import estimate_tokens

DOC = Document(
    source="handbook/example.md",
    title="Example policy",
    text="""# Example policy

Intro paragraph.

## Limits

- Meals: EUR 60 per day.
- Taxis: after 21:00.

## How to claim

Submit within 30 days.

### Late claims

Claims older than 90 days are not paid.
""",
)


def test_whole_document_is_one_chunk():
    (chunk,) = whole_document(DOC)
    assert chunk == Chunk(DOC.source, DOC.title, 0, "", DOC.text.strip(), estimate_tokens(DOC.text.strip()))
    assert chunk.id == "handbook/example.md#0"


def test_markdown_chunks_follow_the_headings():
    chunks = markdown_sections(DOC)
    assert [(c.ordinal, c.heading, c.text) for c in chunks] == [
        (0, "", "Intro paragraph."),
        (1, "Limits", "- Meals: EUR 60 per day.\n- Taxis: after 21:00."),
        (2, "How to claim", "Submit within 30 days."),
        (3, "How to claim > Late claims", "Claims older than 90 days are not paid."),
    ]


def test_chunks_carry_their_title_and_heading_into_the_embedding():
    late = markdown_sections(DOC)[3]
    assert late.embed_text() == "Example policy / How to claim > Late claims\nClaims older than 90 days are not paid."
    assert whole_document(DOC)[0].embed_text().startswith("Example policy\n")


def test_long_sections_are_packed_paragraph_by_paragraph():
    paragraphs = [f"Paragraph {i} " + "word " * 30 for i in range(6)]  # ~40 tokens each
    doc = Document("a.md", "A", "## Big\n\n" + "\n\n".join(paragraphs))
    chunks = markdown_sections(doc, max_tokens=100)
    assert all(c.token_count <= 100 for c in chunks)
    assert all(c.heading == "Big" for c in chunks)
    # Paragraphs are never split when they fit: each chunk is whole paragraphs.
    assert [c.text.count("Paragraph") for c in chunks] == [2, 2, 2]
    assert "\n\n".join(c.text for c in chunks) == "\n\n".join(p.strip() for p in paragraphs)


def test_an_oversized_paragraph_is_split_at_sentence_ends():
    sentence = "This sentence has about ten tokens in it. "
    doc = Document("a.md", "A", sentence * 20)
    chunks = markdown_sections(doc, max_tokens=50)
    assert len(chunks) > 1
    assert all(c.token_count <= 50 and c.text.endswith(".") for c in chunks)


def test_headings_inside_code_blocks_are_not_headings():
    doc = Document("a.md", "A", "## Real\n\n```\n# just a comment\nls\n```\n")
    (chunk,) = markdown_sections(doc)
    assert chunk.heading == "Real" and "# just a comment" in chunk.text


def test_fixed_size_windows_overlap_and_respect_the_limit():
    doc = Document("a.md", "A", " ".join(f"w{i:03d}" for i in range(300)))  # 300 words, 2 tokens each
    chunks = fixed_size(doc, max_tokens=100, overlap=20)
    assert all(c.token_count <= 100 for c in chunks)
    first, second = chunks[0].text.split(), chunks[1].text.split()
    assert first[0] == "w000" and len(first) == 50
    assert second[:10] == first[-10:], "the next window starts 20 tokens (10 words) back"
    assert chunks[-1].text.split()[-1] == "w299", "nothing is lost at the end"


def test_fixed_size_rejects_overlap_as_big_as_the_window():
    with pytest.raises(ValueError):
        fixed_size(DOC, max_tokens=50, overlap=50)


def test_get_chunker_by_name_with_parameters():
    chunker = get_chunker("fixed", max_tokens=60, overlap=10)
    assert all(c.token_count <= 60 for c in chunker(DOC))
    with pytest.raises(ValueError):
        get_chunker("by-vibes")


def test_the_whole_corpus_chunks_cleanly():
    docs = load_corpus()
    chunks = chunk_corpus(docs, get_chunker("markdown"))
    assert len(chunks) > 3 * len(docs)
    assert all(0 < c.token_count <= 300 for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)
    # No text is lost: every word of every document is in some chunk, its
    # heading, or the title.
    by_source: dict[str, str] = {}
    for c in chunks:
        by_source[c.source] = " ".join([by_source.get(c.source, ""), c.title, c.heading.replace(">", " "), c.text])
    for d in docs:
        body_words = [w for w in d.text.split() if not w.startswith("#")]
        assert set(body_words) <= set(by_source[d.source].split()), d.source
