"""Splitting documents into chunks: the unit of retrieval.

A chunk is what gets embedded, searched, and pasted into the prompt. Its
size is a trade-off:

- too big, and its vector is an average of many topics (lesson 02's
  diluted whole documents), and every retrieved chunk costs a lot of
  prompt tokens;
- too small, and a chunk lacks the context to be understood ("It expires
  on 31 March." What does?), and answers get split across chunks.

Three strategies, from naive to structure-aware. All of them are pure
functions from a Document to a list of Chunks, so they're easy to test and
to compare (lesson 07 measures them).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from ragservice import text as textlib
from ragservice.corpus import Document
from ragservice.llm.tokens import estimate_tokens


@dataclass(frozen=True)
class Chunk:
    source: str
    title: str
    ordinal: int  # position within the document, from 0
    heading: str  # where in the document: "Limits" or "Rules > Restricted data"
    text: str
    token_count: int

    @property
    def id(self) -> str:
        return f"{self.source}#{self.ordinal}"

    def embed_text(self) -> str:
        """What gets embedded: the chunk *with* its document title and
        heading. A chunk saying "up to 5 unused days, expire on 31 March" is
        much easier to match to a PTO question when it starts with
        "Paid time off (PTO) policy / Carry-over". This is often called a
        contextual chunk header, and it's one of the cheapest wins in RAG."""
        header = self.title if not self.heading else f"{self.title} / {self.heading}"
        return f"{header}\n{self.text}"


Chunker = Callable[[Document], list[Chunk]]


def _chunk(doc: Document, ordinal: int, heading: str, text: str) -> Chunk:
    text = text.strip()
    return Chunk(doc.source, doc.title, ordinal, heading, text, estimate_tokens(text))


# --- 1. the whole document --------------------------------------------------


def whole_document(doc: Document) -> list[Chunk]:
    """No chunking at all: the baseline to beat."""
    return [_chunk(doc, 0, "", doc.text)]


# --- 2. fixed-size windows ----------------------------------------------------


def fixed_size(doc: Document, max_tokens: int = 200, overlap: int = 40) -> list[Chunk]:
    """Windows of about max_tokens, each starting `overlap` tokens before the
    previous one ended.

    The classic first chunker: it ignores structure entirely and cuts
    wherever the count says, mid-sentence, mid-table, mid-list. The overlap
    exists so that a sentence cut at a boundary appears whole in at least
    one chunk, at the cost of storing (and maybe retrieving) some text twice.
    Windows are cut between words, never inside one.
    """
    if overlap >= max_tokens:
        raise ValueError("overlap must be smaller than max_tokens")
    words = doc.text.split()
    chunks: list[Chunk] = []
    start = 0
    while start < len(words):
        end, size = start, 0
        while end < len(words) and (size + estimate_tokens(words[end] + " ") <= max_tokens or end == start):
            size += estimate_tokens(words[end] + " ")
            end += 1
        chunks.append(_chunk(doc, len(chunks), "", " ".join(words[start:end])))
        if end == len(words):
            break
        # Step back about `overlap` tokens' worth of words for the next window.
        back, back_size = end, 0
        while back > start + 1 and back_size < overlap:
            back -= 1
            back_size += estimate_tokens(words[back] + " ")
        start = back
    return chunks


# --- 3. structure-aware: Markdown sections ------------------------------------

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def markdown_sections(doc: Document, max_tokens: int = 300) -> list[Chunk]:
    """Chunks that follow the document's own structure.

    Authors already split their documents into meaningful pieces: sections
    under headings, paragraphs, list items, table rows. So:

    1. Split at headings. Each section remembers its heading path
       ("Rules > Restricted data").
    2. A section that fits in max_tokens is one chunk.
    3. A longer section is packed paragraph by paragraph (blank-line
       separated blocks: a paragraph, a list, a table, a code block) into
       chunks of at most max_tokens.
    4. A single paragraph longer than max_tokens is split at sentence ends,
       and as a last resort with fixed_size.

    The document's top-level "# Title" heading is dropped from the path:
    the title is already on every chunk.
    """
    chunks: list[Chunk] = []
    for heading, body in _sections(doc.text):
        for piece in _pack(_paragraphs(body), max_tokens):
            chunks.append(_chunk(doc, len(chunks), heading, piece))
    return chunks or [_chunk(doc, 0, "", doc.text)]


def _sections(text: str) -> list[tuple[str, str]]:
    path: list[tuple[int, str]] = []  # (level, heading) of the enclosing headings
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else HEADING.match(line)
        if m:
            level, title = len(m.group(1)), m.group(2).strip()
            path = [(lvl, t) for lvl, t in path if lvl < level]
            if level > 1:  # the "# Title" line is the document title
                path.append((level, title))
            sections.append((" > ".join(t for _, t in path), []))
        else:
            sections[-1][1].append(line)
    return [(heading, "\n".join(lines).strip()) for heading, lines in sections if "\n".join(lines).strip()]


def _paragraphs(body: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _pack(paragraphs: list[str], max_tokens: int) -> list[str]:
    """Greedily join paragraphs into pieces of at most max_tokens."""
    pieces: list[str] = []
    current: list[str] = []
    for para in paragraphs:
        if estimate_tokens(para) > max_tokens:
            # Too big on its own: flush, then split it into sentences and
            # pack those instead.
            if current:
                pieces.append("\n\n".join(current))
                current = []
            sentences = _SENTENCE_END.split(para)
            if len(sentences) == 1:  # one enormous "sentence": cut by size
                fake = Document("", "", para)
                pieces.extend(c.text for c in fixed_size(fake, max_tokens, overlap=0))
            else:
                pieces.extend(_pack(sentences, max_tokens))
            continue
        if current and estimate_tokens("\n\n".join([*current, para])) > max_tokens:
            pieces.append("\n\n".join(current))
            current = []
        current.append(para)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


# --- 4. sentence windows (assignment 03) ---------------------------------------


def sentence_chunks(doc: Document, max_tokens: int = 120, overlap_sentences: int = 1) -> list[Chunk]:
    """Pack whole sentences into chunks of at most max_tokens; each chunk
    starts with the last `overlap_sentences` sentences of the previous one."""
    if overlap_sentences < 0:
        raise ValueError("overlap_sentences must be >= 0")
    sents = textlib.sentences(doc.text)
    chunks: list[Chunk] = []
    start = 0
    while start < len(sents):
        end = start + 1  # always at least one sentence, even if it's too long
        while end < len(sents) and estimate_tokens(" ".join(sents[start : end + 1])) <= max_tokens:
            end += 1
        chunks.append(_chunk(doc, len(chunks), "", " ".join(sents[start:end])))
        if end == len(sents):
            break
        # Overlap, but always move forward by at least one sentence.
        start = max(end - overlap_sentences, start + 1)
    return chunks


CHUNKERS: dict[str, Callable[..., list[Chunk]]] = {
    "whole": whole_document,
    "fixed": fixed_size,
    "markdown": markdown_sections,
    "sentences": sentence_chunks,
}


def get_chunker(name: str, **params) -> Chunker:
    """A chunker by name, with optional parameters: get_chunker("fixed", max_tokens=100)."""
    try:
        return partial(CHUNKERS[name], **params)
    except KeyError:
        raise ValueError(f"unknown chunker {name!r} (want one of {', '.join(CHUNKERS)})") from None


def chunk_corpus(docs: list[Document], chunker: Chunker) -> list[Chunk]:
    return [c for d in docs for c in chunker(d)]
