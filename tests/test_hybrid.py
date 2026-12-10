"""Keyword search, rank fusion and reranking."""

import pytest

from ragservice.embeddings import HashingEmbedder
from ragservice.fusion import rrf
from ragservice.llm import Completion, Usage
from ragservice.rerank import LexicalReranker, LLMReranker, make_reranker
from ragservice.search import SearchConfig, keyword_search, search, vector_search
from ragservice.search_types import SearchResult

E = HashingEmbedder()


def r(chunk_id: int, content: str = "", score: float = 0.0, heading: str = "", title: str = "T") -> SearchResult:
    return SearchResult(chunk_id, f"doc{chunk_id}.md", title, heading, content, score)


@pytest.fixture
def db(corpus_db):
    from ragservice.db import connect

    with connect(corpus_db) as c:
        c.autocommit = True
        yield c


# --- keyword search -------------------------------------------------------------


def test_keyword_search_finds_exact_identifiers(db):
    top = keyword_search(db, "ERR-5009", k=1)[0]
    assert top.source == "runbooks/payments-api-5xx.md" and "ERR-5009" in top.content


def test_keyword_search_ors_the_words(db):
    # No chunk contains every one of these words; with AND semantics this
    # would return nothing.
    results = keyword_search(db, "what happens when the chargeback penguin wins", k=5)
    assert results and results[0].source == "product/disputes-chargebacks.md"


def test_keyword_search_stems_like_postgres(db):
    a = [x.chunk_id for x in keyword_search(db, "refunded", k=5)]
    b = [x.chunk_id for x in keyword_search(db, "refunds", k=5)]
    assert a == b


def test_query_syntax_in_user_input_is_harmless(db):
    for q in ["a:b & | ! ( ) '", "it's <-> 'quoted' \\", "!!!", ""]:
        keyword_search(db, q, k=5)  # must not raise


def test_only_stopwords_match_nothing(db):
    assert keyword_search(db, "what is the", k=5) == []


def test_the_tsvector_follows_the_content(db, collection):
    from ragservice.corpus import Document
    from ragservice.ingest import ingest_documents

    ingest_documents(db, [Document("a.md", "A", "## Kettles\n\nThe kettle is descaled weekly.\n")], E, collection)
    assert keyword_search(db, "kettle", collection=collection)
    ingest_documents(db, [Document("a.md", "A", "## Toasters\n\nThe toaster is cleaned daily.\n")], E, collection)
    assert keyword_search(db, "kettle", collection=collection) == []
    assert keyword_search(db, "toaster", collection=collection)


# --- fusion -----------------------------------------------------------------------


def test_rrf_scores_are_sums_of_reciprocal_ranks():
    fused = rrf([[r(1), r(2), r(3)], [r(3), r(1)]], k=60)
    scores = {x.chunk_id: x.score for x in fused}
    assert scores[1] == pytest.approx(1 / 61 + 1 / 62)
    assert scores[2] == pytest.approx(1 / 62)
    assert scores[3] == pytest.approx(1 / 63 + 1 / 61)
    assert [x.chunk_id for x in fused] == [1, 3, 2]


def test_rrf_rewards_agreement_over_one_first_place():
    fused = rrf([[r(1), r(2)], [r(3), r(2)]], k=60)
    assert fused[0].chunk_id == 2


def test_rrf_ties_break_by_chunk_id():
    assert [x.chunk_id for x in rrf([[r(9)], [r(4)]])] == [4, 9]


def test_rrf_of_nothing():
    assert rrf([[], []]) == []


# --- reranking --------------------------------------------------------------------


def test_lexical_reranker_prefers_rare_matching_words():
    results = [
        r(1, "The policy covers the policy of policies."),
        r(2, "A chargeback is a policy for disputes."),
    ]
    reranked = LexicalReranker(prior_weight=0).rerank("chargeback policy", results)
    assert [x.chunk_id for x in reranked] == [2, 1]


def test_lexical_reranker_counts_headings():
    results = [r(1, "Taxis are allowed after 21:00."), r(2, "Allowed after 21:00.", heading="Taxis")]
    assert LexicalReranker(prior_weight=0).rerank("taxis", results)[0].chunk_id == 2


def test_lexical_reranker_keeps_the_retrieval_order_as_a_prior():
    results = [r(1, "nothing relevant"), r(2, "nothing relevant either")]
    assert [x.chunk_id for x in LexicalReranker().rerank("chargeback", results)] == [1, 2]
    assert LexicalReranker().rerank("anything", []) == []


class ScriptedLLM:
    model, name = "claude-opus-5-5", "scripted"

    def __init__(self, reply: str):
        self.reply, self.prompts = reply, []

    def complete(self, system, messages, max_tokens):
        self.prompts.append(messages[-1].content)
        return Completion(self.reply, self.model, Usage(10, 5), "end_turn")


def test_llm_reranker_follows_the_models_order_defensively():
    llm = ScriptedLLM("3, 1, 3, 99, banana")
    results = [r(10, "a"), r(20, "b"), r(30, "c"), r(40, "d")]
    reranked = LLMReranker(llm, max_candidates=3).rerank("q", results)
    # 3 then 1 as ranked; 2 (left out by the model) after them; the 4th
    # result was never shown to the model and stays last.
    assert [x.chunk_id for x in reranked] == [30, 10, 20, 40]
    assert '<passage id="3">' in llm.prompts[0] and '<passage id="4">' not in llm.prompts[0]


def test_make_reranker():
    assert isinstance(make_reranker("lexical"), LexicalReranker)
    assert isinstance(make_reranker("llm", ScriptedLLM("")), LLMReranker)
    with pytest.raises(ValueError):
        make_reranker("llm")
    with pytest.raises(ValueError):
        make_reranker("dowsing")


# --- the search entry point ---------------------------------------------------------


def test_identifiers_need_keywords_and_hybrid_gets_them(db):
    q = "What does ERR-5003 mean?"

    def has_answer(results):
        return any("ERR-5003: ledger unavailable" in x.content.replace("`", "") for x in results)

    assert not has_answer(vector_search(db, E, q, k=5))
    assert has_answer(keyword_search(db, q, k=5))
    assert has_answer(search(db, E, q, SearchConfig(mode="hybrid", k=5)))


def test_search_modes_return_k(db):
    for mode in ("vector", "keyword", "hybrid"):
        assert len(search(db, E, "on-call compensation", SearchConfig(mode=mode, k=4))) == 4


def test_rerank_needs_a_reranker(db):
    with pytest.raises(ValueError):
        search(db, E, "x", SearchConfig(rerank=True))
    reranked = search(db, E, "chargeback fee", SearchConfig(rerank=True, k=3), reranker=LexicalReranker())
    assert len(reranked) == 3
