"""Small, deterministic text analysis shared by the whole service.

Turning text into comparable *terms* is the oldest trick in search, and it
shows up everywhere here: the fake LLM matches question terms against
sentences, the local embedder hashes terms into vectors, the reranker counts
them. Keeping one implementation means they all agree on what a "word" is.

None of this is clever. Real search engines use proper stemmers (Postgres
uses the Snowball English stemmer, which you'll meet in lesson 05) and
language-specific tokenizers. This is the 80% version, small enough to read.
"""

import re

# Words so common they say nothing about what a text is about. Removing them
# makes "what is the policy for parental leave" match on the words that matter.
STOPWORDS = frozenset(
    """
    a about above after again against all am an and any are as at be because
    been before being below between both but by can could did do does doing
    down during each few for from further had has have having he her here hers
    him his how i if in into is it its itself just me more most my no nor not
    now of off on once only or other our ours out over own same she should so
    some such than that the their theirs them then there these they this those
    through to too under until up very was we were what when where which while
    who whom why will with would you your yours
    """.split()
)

# A word is letters and digits, optionally joined by single hyphens,
# apostrophes or dots, so "ERR-5003", "don't", "3-d" and "p99" stay whole.
WORD = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def words(text: str) -> list[str]:
    """Lowercased words, in order."""
    return WORD.findall(text.lower())


def stem(word: str) -> str:
    """Strip the commonest English suffixes, so "refunds", "refunded" and
    "refunding" all become "refund". Crude on purpose: a few rules, applied
    once, never touching short words or anything with a digit in it."""
    if len(word) <= 3 or any(c.isdigit() for c in word):
        return word
    for suffix, replacement in (
        ("ies", "y"),
        ("sses", "ss"),
        ("ing", ""),
        ("ed", ""),
        ("es", "e"),
        ("s", ""),
    ):
        if word.endswith(suffix):
            base = word[: -len(suffix)] + replacement
            # Keep at least three characters, and don't strip the "s" from
            # words that end in "ss", "us" or "is" ("access", "status", "basis").
            if len(base) < 3 or (suffix == "s" and word[-2] in "sui"):
                return word
            if suffix in ("ing", "ed") and len(base) >= 4 and base[-1] == base[-2] and base[-1] not in "lsz":
                base = base[:-1]  # "stopped" -> "stopp" -> "stop"
            return _drop_e(base)
    return _drop_e(word)


def _drop_e(word: str) -> str:
    # "expire", "expires", "expired" and "expiring" must meet in one stem:
    # "expir". Dropping a final "e" from longer words gets them there.
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


def terms(text: str) -> list[str]:
    """Stemmed words without stopwords: the units we match on."""
    return [stem(w) for w in words(text) if w not in STOPWORDS]


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9`*\"(])")
# Emphasis, code and heading markers vanish; table pipes become spaces.
# Underscores stay: they are part of identifiers like analytics_cdc.
_MARKUP = re.compile(r"[*`#>]+")


def sentences(text: str) -> list[str]:
    """Split text into sentence-sized pieces.

    Markdown makes "sentence" fuzzy: a bullet, a table row or a heading is a
    unit of meaning even without a full stop. So every line is its own piece,
    paragraphs are first joined back together from their wrapped lines, and
    long lines are split again at sentence ends. Markup characters are
    dropped, so the pieces read like plain text.
    """
    pieces: list[str] = []
    for block in _blocks(text):
        clean = _MARKUP.sub("", block).replace("|", " ")
        clean = re.sub(r"\s+", " ", clean).strip()
        if clean.startswith("- "):
            clean = clean[2:]
        pieces.extend(p.strip() for p in _SENTENCE_END.split(clean) if p.strip())
    # A table separator row like |---|---| is all dashes once the pipes go.
    return [p for p in pieces if re.search(r"[A-Za-z0-9]", p)]


def _blocks(text: str) -> list[str]:
    """Logical lines: wrapped paragraph lines and bullet continuations are
    joined; headings, bullets, table rows and code lines start a new block."""
    blocks: list[str] = []
    current: list[str] = []
    in_code = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            if current:
                blocks.append(" ".join(current))
                current = []
            continue
        starts_new = (
            in_code
            or not stripped
            or stripped.startswith(("#", "- ", "* ", "|", ">"))
            or re.match(r"\d+\. ", stripped)
        )
        if starts_new and current:
            blocks.append(" ".join(current))
            current = []
        if stripped:
            if in_code or stripped.startswith(("#", "|")):
                blocks.append(stripped)
            else:
                current.append(stripped)
    if current:
        blocks.append(" ".join(current))
    return blocks
