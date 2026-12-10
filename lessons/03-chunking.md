# Lesson 03: Chunking Strategies

> **Code for this lesson:** `git checkout lesson-03`
> Files: `src/ragservice/chunking.py`, `src/ragservice/embeddings/__main__.py` (`--chunker`), `tests/test_chunking.py`

Lesson 02 ended with whole documents losing to the public holidays page.
The fix everyone reaches for is **chunking**: cut documents into smaller
pieces, embed each piece, search the pieces. It sounds like a detail. It's
one of the biggest levers on RAG quality you have, and the one most often
left at whatever default a tutorial used.

## Why chunks

A chunk is the unit of everything downstream:

- **The unit of meaning in the index.** Its vector is the average of
  everything in it. A chunk about one thing has a sharp vector; a chunk
  about five things has a blurry one.
- **The unit of retrieval.** Search returns chunks, not documents.
- **The unit of cost.** Every chunk you put in the prompt is paid for, in
  tokens, on every question (lesson 01). Five 200-token chunks is 1,000
  tokens; five whole documents could be 10,000.
- **The unit of citation.** The answer cites a chunk, and a reader checks
  it. A citation pointing at a 3,000-word page isn't much of a citation.

So chunk size is a trade-off between two failures:

| Too big | Too small |
|---|---|
| Vectors average many topics: matching gets fuzzy | A chunk lacks context: "It expires on 31 March." What does? |
| Each retrieved chunk costs many tokens | An answer that spans two chunks needs both retrieved |
| Fewer, coarser citations | Many near-identical neighbours compete for the top k |

There's no universal right size. There's the right size for *your*
documents and *your* questions, which is why lesson 07 measures it.

## The chunk

```python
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
```

And one small method that matters more than it looks:

```python
def embed_text(self) -> str:
    header = self.title if not self.heading else f"{self.title} / {self.heading}"
    return f"{header}\n{self.text}"
```

A chunk saying "You can carry over up to 5 unused days... expire on 31
March" never says "PTO". Embedded on its own, a question about PTO
carry-over has less to match. Embedded as **"Paid time off (PTO) policy /
Carry-over"** plus the text, it matches on the title too. Prepending the
document title and section path is called a *contextual chunk header*, and
it's nearly free: a few tokens per chunk, at embedding time only.

A chunker is a pure function `Document -> list[Chunk]`. Three of them, from
naive to structure-aware, in `src/ragservice/chunking.py`.

## Strategy 1: the whole document

```python
def whole_document(doc: Document) -> list[Chunk]:
    return [_chunk(doc, 0, "", doc.text)]
```

The baseline. Keep it around: you'll compare everything else against it,
and for short, single-topic documents it's genuinely fine.

## Strategy 2: fixed-size windows

```python
def fixed_size(doc: Document, max_tokens: int = 200, overlap: int = 40) -> list[Chunk]:
```

Walk through the words; cut every ~200 tokens; start each window 40 tokens
before the previous one ended. This is the default in many frameworks, and
it has one virtue: it's simple and predictable.

The **overlap** is there because the cut lands anywhere: in the middle of
a sentence, a table, a numbered procedure. With 40 tokens of overlap, a
sentence cut at a boundary still appears whole in one of the two
neighbouring chunks. The price is storing and embedding about 20% of the
text twice, and sometimes retrieving the same sentence in two chunks.

What fixed windows ignore is everything the author did to organise the
document: headings, paragraphs, lists, tables. A window can start halfway
through "## Limits" and end halfway through "## How to claim", averaging two
topics into one vector.

## Strategy 3: follow the structure

Authors already split their documents into meaningful pieces. Markdown
tells you where: headings, blank lines, list items, table rows.
`markdown_sections`:

1. splits at headings, and remembers the **heading path** for each section
   (`"How to claim > Late claims"`);
2. keeps a section whole if it fits in `max_tokens` (300 by default);
3. packs a longer section paragraph by paragraph into chunks that fit;
4. splits a single paragraph that's too long at sentence ends, and only as
   a last resort by size.

```python
for heading, body in _sections(doc.text):
    for piece in _pack(_paragraphs(body), max_tokens):
        chunks.append(_chunk(doc, len(chunks), heading, piece))
```

Two details worth reading in the code: `_sections` ignores `#` lines inside
code fences (a shell comment isn't a heading), and the top-level `# Title`
is dropped from the path because the title is already on every chunk.

On the expenses policy:

```
handbook/expenses.md#0 |              | 20 tokens  'This policy applies from 1 February 2026 ...'
handbook/expenses.md#1 | The rule     | 40 tokens  'Spend Larkspur's money as if it were ...'
handbook/expenses.md#2 | Limits       | 103 tokens '- **Meals while travelling:** up to ...'
handbook/expenses.md#3 | How to claim | 49 tokens  'Submit claims in the expense tool ...'
handbook/expenses.md#4 | Corporate cards | 36 tokens 'Managers and frequent travellers ...'
```

Every chunk is about one thing, and its heading says what.

## The corpus in numbers

| Chunker | Chunks | Avg tokens | Max | Total tokens stored |
|---|---|---|---|---|
| whole | 81 | 264 | 844 | 21,403 |
| fixed (200, overlap 40) | 187 | 132 | 172 | 24,697 |
| fixed (100, overlap 20) | 345 | 74 | 87 | 25,659 |
| markdown (300) | 326 | 60 | 238 | 19,605 |

Notice the last column. Overlap costs storage (and embedding calls, which
cost money with a real embedder): fixed windows store 15–20% more text than
the corpus contains. Markdown chunking stores *less* than the corpus,
because headings move from the text into the `heading` field.

Notice also that markdown chunks are small, 60 tokens on average, because
Larkspur's sections are short. That's the author's choice of granularity,
and it's usually a better one than any fixed number.

## Try it

The search CLI from lesson 02 now takes `--chunker`:

```bash
python -m ragservice.embeddings --chunker whole    -k 3 "when do carried over PTO days expire"
python -m ragservice.embeddings --chunker fixed    -k 3 "when do carried over PTO days expire"
python -m ragservice.embeddings --chunker markdown -k 3 "when do carried over PTO days expire"
```

```
== whole
 0.360  handbook/pto-policy-2025.md#0
 0.298  handbook/pto-policy.md#0
 0.188  handbook/holidays-2027.md#0
== fixed
 0.360  handbook/pto-policy-2025.md#0
 0.345  handbook/pto-policy.md#0
 0.249  handbook/pto-policy.md#1
== markdown
 0.454  handbook/pto-policy-2025.md#2  (Carry-over)
 0.427  handbook/pto-policy.md#2  (Carry-over)
 0.332  handbook/pto-policy-2025.md#1  (How much)
```

With markdown chunks, the top results are exactly the "Carry-over"
sections, with clearly higher scores. And the meal limit:

```bash
python -m ragservice.embeddings --chunker markdown -k 3 "what is the meal limit when travelling"
```

```
 0.429  handbook/expenses-2025.md#1  (Limits)
 0.372  handbook/travel.md#3  (Travel insurance and safety)
 0.332  handbook/expenses.md#2  (Limits)
```

Right section, and still the **2025** policy on top. Chunking fixes
dilution. It does nothing about two documents that say almost the same
thing with different numbers; that problem waits for the boss.

Now look at what you've been doing: running a handful of queries and
eyeballing the output. It's how everyone starts, and it's how teams ship
changes that make things worse on the 90% of questions they didn't try.
Hold that thought until lesson 06.

Then:

1. Run `"how many vacation days do I get"` with all three chunkers. Explain
   the holidays-page result from the chunk's text and heading.
2. Print the chunks of a long document, for example in a Python shell:
   `[print(c.heading, c.token_count) for c in markdown_sections(doc)]` for
   `engineering/on-call.md`. Do the same with `fixed_size` and read where
   the cuts land.
3. Try `get_chunker("markdown", max_tokens=80)`. Which sections get split,
   and what do the pieces look like?

## Common mistakes

- **Using a tutorial's chunk size without measuring.** 512 tokens with 50
  overlap is a default, not a finding.
- **Chunking away the context.** Without a title or heading, small chunks
  become ambiguous. Add the contextual header.
- **Cutting tables and code blocks in half.** A table row without its
  header row is a list of numbers.
- **Forgetting that chunking changes IDs.** A chunk ID (`source#3`) is
  only stable as long as the chunker and the document are. Anything keyed on
  chunk IDs (eval labels, caches) must survive re-chunking; lesson 06
  labels evals by *document and quote* for exactly this reason.
- **Overlap as a cure-all.** It fixes cut sentences and costs storage and
  duplicate results.

## Summary

- The chunk is the unit of meaning, retrieval, cost and citation.
- Big chunks blur; small chunks lose context. The right size depends on the
  documents and the questions, so it must be measured.
- Fixed-size windows ignore structure; overlap patches the cuts at a cost.
- Structure-aware chunking follows headings and paragraphs, which authors
  already chose for meaning.
- Prepend the title and heading path to what you embed.

**Assignment:** [A03: sentence chunks](../assignments/A03-sentence-chunks.md).
**Next:** [Lesson 04: pgvector](04-pgvector.md).
