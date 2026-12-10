"""Assignment 08: a grounding checker. Run with: pytest --assignment a08"""

from ragservice.grounding import Issue, check_grounding
from ragservice.prompt import REFUSAL

SOURCES = [
    "Meals while travelling: up to EUR 60 per day, including tips. Alcohol is not reimbursed.",
    "Taxis are allowed when public transport is impractical or after 21:00.",
]


def test_a_supported_cited_answer_has_no_issues():
    assert check_grounding("Meals are reimbursed up to EUR 60 per day, including tips [1].", SOURCES) == []


def test_several_sentences_each_checked():
    answer = "Meals are up to EUR 60 per day [1]. Taxis are allowed after 21:00 [2]."
    assert check_grounding(answer, SOURCES) == []


def test_a_sentence_without_a_citation():
    answer = "Meals are up to EUR 60 per day [1]. Hotels are capped at EUR 160 per night."
    assert check_grounding(answer, SOURCES) == [Issue("uncited", "Hotels are capped at EUR 160 per night.")]


def test_a_citation_that_points_nowhere():
    assert check_grounding("Meals are up to EUR 60 per day [3].", SOURCES) == [
        Issue("invalid_citation", "Meals are up to EUR 60 per day [3].")
    ]
    assert check_grounding("Meals are up to EUR 60 per day [0].", SOURCES)[0].kind == "invalid_citation"


def test_invalid_wins_over_other_problems_in_the_same_sentence():
    assert [i.kind for i in check_grounding("Hotels cost EUR 160 per night [1, 5].", SOURCES)] == ["invalid_citation"]


def test_a_cited_sentence_the_source_does_not_support():
    answer = "Hotels in London are capped at EUR 220 per night [2]."
    assert check_grounding(answer, SOURCES) == [Issue("unsupported", answer)]


def test_support_is_checked_against_the_cited_sources_only():
    # True according to source 1, but it cites source 2.
    answer = "Meals are up to EUR 60 per day, including tips [2]."
    assert [i.kind for i in check_grounding(answer, SOURCES)] == ["unsupported"]
    # Citing both is fine.
    assert check_grounding("Meals are up to EUR 60 per day, including tips [1, 2].", SOURCES) == []
    assert check_grounding("Meals are up to EUR 60 per day, including tips [2][1].", SOURCES) == []


def test_the_support_threshold():
    # Content terms: meal, up, eur, 60, day, london, hotel, cap -> 5 of 8 supported.
    answer = "Meals up to EUR 60 per day, London hotels capped [1]."
    assert check_grounding(answer, SOURCES, min_support=0.6) == []
    assert [i.kind for i in check_grounding(answer, SOURCES, min_support=0.7)] == ["unsupported"]


def test_refusals_and_empty_answers_are_grounded():
    assert check_grounding(REFUSAL, SOURCES) == []
    assert check_grounding("", SOURCES) == []


def test_a_citation_alone_is_not_a_sentence():
    assert check_grounding("Taxis are allowed after 21:00. [2]", SOURCES) == []


def test_api_reports_grounded(client):
    good = client.post("/answer", json={"question": "How long are idempotency keys remembered?"}).json()
    assert good["grounded"] is True
    refused = client.post("/answer", json={"question": "Which bank holds the company pension fund?"}).json()
    assert refused["refused"] and refused["grounded"] is True
