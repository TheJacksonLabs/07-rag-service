"""A local, deterministic embedder built from hashed text features.

An embedding model turns text into a fixed-length vector so that texts with
similar meaning get similar vectors. A real one is a neural network. This
one is a *feature hashing* trick that needs no model, no download and no
GPU, and still gives genuinely useful similarity:

1. Extract features from the text:
   - each term (stemmed word without stopwords), the strongest signal;
   - pairs of adjacent terms ("parental leave"), for a little word order;
   - character 3-, 4- and 5-grams of each word ("refund" -> "<re", "ref",
     "efu", ...), so "reimbursment" (a typo) still looks like "reimbursement";
   - concept features from a hand-made thesaurus (synonyms.py), so
     "vacation" and "PTO" share something.
2. Weight them: 1 + log(count), so a word repeated ten times counts about
   three times as much as once, not ten.
3. Hash each feature to one of `dim` positions (and a sign), and add its
   weight there. Collisions happen, but with 512 positions and signed
   hashing they mostly cancel out.
4. Normalise to unit length, so the dot product of two vectors is their
   cosine similarity.

Why hashing instead of a vocabulary? A vocabulary must be built from a
corpus, and changes when the corpus does. Hashing is stateless: any text,
any time, the same vector.
"""

import math
import zlib
from collections import Counter

import numpy as np

from ragservice.embeddings.base import Kind
from ragservice.embeddings.synonyms import CONCEPTS
from ragservice.text import stem, terms, words

# How much each kind of feature counts, by its prefix.
WEIGHTS = {
    "w": 1.0,  # a term
    "b": 0.5,  # two adjacent terms
    "c": 0.15,  # a character n-gram: many per word, each weak
    "k": 1.0,  # a concept from the thesaurus
}


def _hash(feature: str) -> int:
    # zlib.crc32, not Python's hash(): hash() of a string changes every time
    # the interpreter starts (hash randomisation), and our vectors are stored
    # in a database and must mean the same thing tomorrow.
    return zlib.crc32(feature.encode("utf-8"))


def features(text: str) -> Counter:
    """How often each feature occurs in a text."""
    out: Counter = Counter()
    ts = terms(text)
    for t in ts:
        out["w:" + t] += 1
        for n in (3, 4, 5):
            padded = f"<{t}>"
            for i in range(len(padded) - n + 1):
                out["c:" + padded[i : i + n]] += 1
    for a, b in zip(ts, ts[1:]):
        out[f"b:{a} {b}"] += 1
    # Concepts are looked up on all words (stopwords included), so phrases
    # like "time off" and "day off" are found.
    stems = [stem(w) for w in words(text)]
    for n in (1, 2, 3):
        for i in range(len(stems) - n + 1):
            phrase = " ".join(stems[i : i + n])
            if phrase in CONCEPTS:
                out["k:" + CONCEPTS[phrase]] += 1
    return out


# Part of the embedder's name, so it's stored with every vector. Bump it
# whenever a change (a new feature, a weight, a thesaurus entry) would change
# vectors: stored vectors from the old version are then incomparable, and
# ingest refuses to mix them into the same collection.
VERSION = 2


class HashingEmbedder:
    def __init__(self, dim: int = 512):
        self.dim = dim
        self.name = f"hashing-v{VERSION}-{dim}"

    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray:
        # This embedder is symmetric: questions and documents are embedded
        # the same way, so `kind` is accepted and ignored.
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feature, count in features(text).items():
                weight = WEIGHTS[feature[0]] * (1.0 + math.log(count))
                h = _hash(feature)
                # One bit of the hash picks the sign, so two features that
                # collide on a position cancel out on average instead of
                # always adding up.
                sign = 1.0 if h & 0x80000000 else -1.0
                out[row, h % self.dim] += sign * weight
            norm = np.linalg.norm(out[row])
            if norm > 0:
                out[row] /= norm
        return out
