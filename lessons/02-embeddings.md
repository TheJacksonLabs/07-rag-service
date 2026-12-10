# Lesson 02: Embeddings

> **Code for this lesson:** `git checkout lesson-02`
> Files: `src/ragservice/embeddings/` (`base.py`, `hashing.py`, `synonyms.py`, `voyage.py`, `__main__.py`), `src/ragservice/memory_index.py`, `tests/test_embeddings.py`

Lesson 01 ended with retrieval by hand: you picked the right document and
passed it with `--source`. This lesson automates the picking. The core idea
of modern search is to turn every piece of text into a **vector**, a list of
numbers, such that texts about the same thing get vectors that point the
same way. Then "find relevant documents" becomes "find nearby vectors",
which computers are very good at.

## What an embedding is

An **embedding** is a fixed-length vector of floats that represents a text.
Ours have 512 numbers; commercial models use 256 to 3,072. The numbers mean
nothing individually. What matters is geometry:

- texts about the same thing → vectors that point in similar directions;
- unrelated texts → vectors at right angles.

"Point in similar directions" is measured with **cosine similarity**, the
cosine of the angle between two vectors (`src/ragservice/embeddings/base.py`):

```python
def cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))
```

1 means the same direction, 0 unrelated, negative unusual. If every vector
is scaled to length 1 (*normalised*), cosine similarity is just the dot
product, which is why embedders normalise their output and why databases
can compare vectors so fast.

## Where real embeddings come from

A real embedding model is a neural network trained on enormous amounts of
text so that, for example, a question and the passage that answers it end
up close together. It learns that "vacation", "PTO" and "time off" are
related, that "my laptop was stolen" is about the same thing as "I lost my
computer", across languages, without anyone writing those rules.

You'd call one through an API (Voyage AI, which Anthropic recommends, or
others) or run an open model locally. `src/ragservice/embeddings/voyage.py`
is an adapter for Voyage, behind the same interface as everything else:

```python
class Embedder(Protocol):
    name: str  # identifies the model; stored with every vector
    dim: int

    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray: ...
```

Two details of that interface come from how real models work:

- **`kind`**: many models embed questions and documents *differently*
  ("asymmetric" embeddings), because a 10-word question and the 300-word
  passage answering it look nothing alike. Always say which one you're
  embedding.
- **`name`**: vectors from different models (or the same model with a
  different dimension) live in different spaces. Comparing them is
  meaningless, so the name is stored next to every vector (lesson 04) and
  changing models means re-embedding everything.

## Our embedder: feature hashing

This course runs offline, so the default embedder needs no model at all.
`src/ragservice/embeddings/hashing.py` builds vectors from **hashed
features**, the same trick spam filters used for years:

1. **Extract features.** For each text:
   - every *term* (lesson 01's `terms()`: lowercased, stemmed, stopwords
     dropped): `w:refund`, `w:card`;
   - every pair of adjacent terms: `b:parental leave`, for a little word
     order;
   - character 3-, 4- and 5-grams of each term: `<re`, `ref`, `efu`, ...,
     so a typo shares most of its n-grams with the right spelling;
   - *concepts* from a small hand-written thesaurus
     (`synonyms.py`): "vacation", "PTO" and "time off" all add `k:time-off`.
2. **Weight them:** each kind has a weight (terms 1.0, n-grams 0.15 each),
   and repeated features count `1 + log(count)`, so a word used ten times
   counts about three times as much as once.
3. **Hash** each feature to one of 512 positions, with a sign:

```python
for feature, count in features(text).items():
    weight = WEIGHTS[feature[0]] * (1.0 + math.log(count))
    h = _hash(feature)
    sign = 1.0 if h & 0x80000000 else -1.0
    out[row, h % self.dim] += sign * weight
```

4. **Normalise** to length 1.

Why hash instead of keeping a vocabulary ("refund" is position 1,734)? A
vocabulary has to be built from a corpus and changes when the corpus
changes, which would change every stored vector. Hashing is stateless:
any text, any day, same vector. Collisions (two features landing on the
same position) happen, but the random sign makes them cancel out on
average.

One sharp edge: `_hash` uses `zlib.crc32`, not Python's `hash()`. Python
randomises string hashes every time the interpreter starts, so `hash()`
would give different vectors in different processes, and vectors stored
in a database yesterday would be garbage today. There's a test for exactly
this (`test_vectors_are_the_same_in_every_process`).

### What it gets right and wrong

```bash
python -m ragservice.embeddings --compare "vacation" "PTO" "parental leave"
python -m ragservice.embeddings --compare "my laptop was stolen" "I lost my computer" "the printer is jammed"
```

```
 0.425  'vacation' ~ 'PTO'
 0.040  'vacation' ~ 'parental leave'
 0.255  'my laptop was stolen' ~ 'I lost my computer'
-0.007  'my laptop was stolen' ~ 'the printer is jammed'
```

It gets these right only because "laptop/computer" and "vacation/PTO" are
in the thesaurus. Ask about something the thesaurus doesn't know and it
falls back to shared words and spellings. That's the honest summary: a
hashing embedder captures **words, word forms and typos**, plus whatever
synonyms you wrote down. A trained model captures **meaning**. You'll see
the consequences in lesson 05, where keyword search turns out to be nearly
as good as our vectors, and in lesson 07, where you measure it.

The rest of the course doesn't care: everything talks to the `Embedder`
interface, and `RAG_EMBEDDER=voyage` swaps in a real model.

## Searching: brute force first

With vectors, search is: embed the query, compute its similarity with every
stored vector, keep the best k. `src/ragservice/memory_index.py`:

```python
def search(self, query: str, k: int = 5) -> list[Hit]:
    q = self.embedder.embed([query], kind="query")[0]
    scores = self.matrix @ q
    order = np.argsort(-scores, kind="stable")[:k]
    return [Hit(self.ids[i], float(scores[i])) for i in order]
```

`self.matrix @ q` is one matrix-vector product: one dot product per stored
vector. For thousands of vectors it takes well under a millisecond. This is
**exact** nearest-neighbour search, and it's what you should use until you
can measure that it's too slow. (The stable sort makes ties come back in a
fixed order. Non-deterministic result order is a classic source of flaky
tests.)

## Try it

```bash
python -m ragservice.embeddings "the ledger replica is behind"
python -m ragservice.embeddings "what happens when a customer disputes a payment"
python -m ragservice.embeddings "how many vacation days do I get"
```

The first two work well. The third:

```
 0.295  handbook/holidays-2027.md
 0.276  handbook/pto-policy-2025.md
 0.267  handbook/pto-policy.md
 0.254  handbook/offboarding.md
 0.226  runbooks/webhook-delivery-failures.md
```

Three problems in one result:

1. The best match is the public holidays page: it's full of "day" and
   holiday words.
2. The **2025** PTO policy ranks above the current one. They're nearly the
   same text, and the old one is shorter, so its vector is less diluted.
3. The scores are close together. 0.295 versus 0.267 is not a confident
   ranking.

Each document became *one* vector. A long page about many things averages
into a vector that's a bit about everything. The answer to "how many days"
is one sentence in a 300-word page; the rest of the page dilutes it. That's
the problem lesson 03 solves, by embedding smaller pieces.

Then:

1. Try `"what is the timeout for card authorisation"` and
   `"reimbursment for food on a trip"` (with the typo).
2. Compare a few phrases with `--compare`. Find a pair of synonyms the
   thesaurus doesn't know, and see the similarity collapse.
3. Read `features("parental leave")` in a Python shell:
   `from ragservice.embeddings.hashing import features`.

## Common mistakes

- **Mixing vectors from different models**, or the same model at different
  dimensions. The numbers will compare without error and mean nothing.
  Store the embedder's name with the vectors.
- **Using Python's `hash()`** for anything stored. Randomised per process.
- **Forgetting to normalise**, then using the dot product as if it were
  cosine similarity. Long texts win for no reason.
- **Embedding queries and documents differently by accident** (or the same
  way when the model expects a `kind`).
- **Reading absolute scores as confidence.** 0.3 means nothing on its own;
  only the ranking and the gaps matter, and they differ between models.
- **Reaching for an approximate index before you need one.** Brute force
  over 100,000 vectors is still only milliseconds.

## Summary

- An embedding maps text to a vector; similar texts get similar directions,
  measured by cosine similarity (the dot product, once normalised).
- Real models learn meaning; our hashing embedder captures words, word
  forms, typos and a hand-written thesaurus, deterministically and offline.
- Everything uses the `Embedder` interface, with a `kind` (query or
  document) and a `name` that identifies the vector space.
- Exact brute-force search is a matrix-vector product: simple, fast enough
  for a long time.
- Whole documents make poor vectors: the one sentence you need gets diluted
  by everything around it.

**Assignment:** [A02: diverse results with MMR](../assignments/A02-mmr.md).
**Next:** [Lesson 03: chunking strategies](03-chunking.md).
