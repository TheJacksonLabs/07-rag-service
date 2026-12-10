"""The local embedder gives useful, deterministic similarity, and brute-force
search over the corpus finds the right documents."""

import os
import subprocess
import sys

import numpy as np
import pytest

from ragservice.config import Settings
from ragservice.corpus import load_corpus
from ragservice.embeddings import HashingEmbedder, cosine, make_embedder
from ragservice.memory_index import InMemoryIndex

E = HashingEmbedder()


def sim(a: str, b: str) -> float:
    va, vb = E.embed([a, b])
    return cosine(va, vb)


def test_vectors_have_a_fixed_size_and_unit_length():
    v = E.embed(["How many vacation days do I get?", "ERR-5003"])
    assert v.shape == (2, 512) and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)


def test_text_with_nothing_to_embed_is_the_zero_vector():
    v = E.embed(["", "the and of"])  # empty, and nothing but stopwords
    assert not v.any()


def test_vectors_are_the_same_in_every_process():
    """Stored vectors must mean the same thing tomorrow, so no Python hash()."""
    code = "from ragservice.embeddings import HashingEmbedder; print(HashingEmbedder().embed(['parental leave'])[0].tobytes().hex())"
    outputs = {
        subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                       env={**os.environ, "PYTHONHASHSEED": seed}).stdout
        for seed in ("1", "2")
    }
    assert len(outputs) == 1
    assert outputs.pop().strip() == E.embed(["parental leave"])[0].tobytes().hex()


def test_word_forms_match():
    assert sim("refunds", "refunded") == pytest.approx(1.0)


def test_typos_still_look_alike():
    assert sim("reimbursment", "reimbursement") > 0.2
    assert sim("reimbursment", "reimbursement") > 5 * abs(sim("reimbursment", "chargeback"))


def test_thesaurus_synonyms_are_close():
    assert sim("vacation", "PTO") > 0.4
    assert sim("vacation", "PTO") > sim("vacation", "parental leave")


def test_similar_sentences_beat_unrelated_ones():
    q = "How long do refunds take to reach the card?"
    assert sim(q, "Refunds reach the customer's card in 5 to 10 working days.") > sim(
        q, "Laptops are replaced every three years."
    )


def test_cosine():
    assert cosine(np.array([1.0, 0]), np.array([2.0, 0])) == pytest.approx(1.0)
    assert cosine(np.array([1.0, 0]), np.array([0, 3.0])) == pytest.approx(0.0)
    assert cosine(np.array([0.0, 0]), np.array([1.0, 0])) == 0.0


def test_make_embedder():
    e = make_embedder(Settings(embedding_dim=256))
    assert isinstance(e, HashingEmbedder) and e.dim == 256 and e.name == "hashing-v1-256"
    with pytest.raises(ValueError):
        make_embedder(Settings(embedder="telepathy"))


@pytest.fixture(scope="module")
def corpus_index():
    docs = load_corpus()
    index = InMemoryIndex(E)
    index.add([d.source for d in docs], [f"{d.title}\n{d.text}" for d in docs])
    return index


@pytest.mark.parametrize(
    "query, expected",
    [
        ("the ledger replica is behind the primary", "runbooks/ledger-db-replication-lag.md"),
        ("what happens when a customer disputes a payment", "product/disputes-chargebacks.md"),
        ("reimbursement for food on a business trip", "handbook/travel.md"),
        ("I lost my yubikey", "handbook/passwords-and-2fa.md"),
    ],
)
def test_whole_document_search_finds_the_obvious_ones(corpus_index, query, expected):
    assert corpus_index.search(query, k=1)[0].id == expected


def test_search_results_are_sorted_and_deterministic(corpus_index):
    hits = corpus_index.search("how many vacation days do I get", k=5)
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    assert hits == corpus_index.search("how many vacation days do I get", k=5)
    assert "handbook/pto-policy.md" in [h.id for h in hits[:3]]
