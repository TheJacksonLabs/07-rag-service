# Assignment 03: Sentence Chunks

**Goal:** write a fourth chunker that packs **whole sentences** into
windows, with an overlap measured in sentences instead of tokens.

**Time:** about 1 hour (day 148, after lesson 03).
**Start from:** `git checkout -b a03 lesson-03`

## Why

Fixed-size windows cut mid-sentence; markdown sections depend on the author
having written good headings. Sentence windows sit in between: they work on
any prose, and never cut a sentence in half. Sentence-window chunking is a
common choice for documents without useful structure (transcripts, emails,
PDFs converted to text).

## The task

In `src/ragservice/chunking.py`, add:

```python
def sentence_chunks(doc: Document, max_tokens: int = 120, overlap_sentences: int = 1) -> list[Chunk]:
```

and register it in `CHUNKERS` as `"sentences"`.

1. Split the text with `ragservice.text.sentences(doc.text)` (lesson 01's
   helper: it strips Markdown markup, and turns headings, bullets and table
   rows into separate pieces).
2. Starting from the first sentence, add sentences to a chunk while the
   sentences **joined with single spaces** have at most `max_tokens`
   (`estimate_tokens`).
3. A chunk always has at least one sentence. A single sentence longer than
   `max_tokens` becomes a chunk on its own.
4. The next chunk starts with the last `overlap_sentences` sentences of the
   previous chunk, **but always at least one sentence later** than the
   previous chunk started (otherwise a one-sentence chunk with overlap 1
   would repeat forever).
5. The last chunk ends with the last sentence; no empty chunks.
6. Every chunk has `heading=""`, ordinals from 0, `token_count =
   estimate_tokens(text)`, and the document's `source` and `title`.
7. A document with no sentences gives `[]`. `overlap_sentences < 0` raises
   `ValueError`.

## Done when

```bash
pytest --assignment a03
pytest
```

Then compare it with the others:

```bash
python -m ragservice.embeddings --chunker sentences -k 3 "when do carried over PTO days expire"
```

## Hints

<details>
<summary>Hint 1: two indices</summary>

Keep `start` (first sentence of the current chunk) and grow `end` while
`" ".join(sents[start:end + 1])` still fits. After emitting
`sents[start:end]`, the next start is `max(end - overlap_sentences, start + 1)`.

</details>

<details>
<summary>Hint 2: when to stop</summary>

Stop as soon as a chunk includes the last sentence. Without that check, an
overlap makes you emit a final chunk that's entirely contained in the
previous one.

</details>

## Think about it

1. Headings become sentences here ("Carry-over"), not a heading path. Is
   that better or worse than `markdown_sections`' contextual header? How
   could you get both?
2. An overlap of one sentence on a 120-token window is ~15% duplication.
   What would you measure to decide whether it's worth it?
