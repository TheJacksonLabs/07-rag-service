from ragservice.text import sentences, stem, terms, words


def test_words_keep_identifiers_whole():
    assert words("Check ERR-5003 and the p99, don't panic.") == ["check", "err-5003", "and", "the", "p99", "don't", "panic"]


def test_stemming_joins_word_forms():
    assert {stem(w) for w in ["refund", "refunds", "refunded", "refunding"]} == {"refund"}
    assert {stem(w) for w in ["expire", "expires", "expired", "expiring"]} == {"expir"}
    assert stem("policies") == "policy"
    assert stem("stopped") == "stop"
    # Words that only look plural are left alone.
    assert [stem(w) for w in ["access", "status", "basis", "gas"]] == ["access", "status", "basis", "gas"]


def test_terms_drop_stopwords():
    assert terms("What is the policy for the refunds?") == ["policy", "refund"]


def test_sentences_understand_markdown():
    text = (
        "# Title\n\nA wrapped\nparagraph. Second sentence here.\n\n"
        "- **Bold** bullet\n  continued\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    )
    assert sentences(text) == [
        "Title",
        "A wrapped paragraph.",
        "Second sentence here.",
        "Bold bullet continued",
        "a b",
        "1 2",
    ]
