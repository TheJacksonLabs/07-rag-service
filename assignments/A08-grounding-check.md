# Assignment 08: A Grounding Checker

**Goal:** check every answer, in production, for sentences that cite
nothing, cite a source that doesn't exist, or say things their cited
source doesn't support.

**Time:** about 1.5 hours (day 154, after lesson 08).
**Start from:** `git checkout -b a08 lesson-08`

## Why

The eval measures grounding on 42 labelled questions. Users ask thousands
of unlabelled ones. A cheap, deterministic check that runs on *every*
answer catches the obvious failures (an invented citation, an uncited
claim) as they happen, and lets the API flag answers a user should
double-check.

## The task

### 1. `check_grounding`

Create `src/ragservice/grounding.py`:

```python
@dataclass(frozen=True)
class Issue:
    kind: Literal["uncited", "invalid_citation", "unsupported"]
    sentence: str


def check_grounding(answer: str, sources: list[str], min_support: float = 0.5) -> list[Issue]:
```

`sources[0]` is the text of source `[1]`, and so on.

1. A refusal (`ragservice.answer.is_refusal`) or an empty answer has no
   issues.
2. Split the answer with `ragservice.text.sentences`. Each sentence is
   checked on its own; the `Issue.sentence` is that piece, exactly as
   `sentences` returns it.
3. A sentence's **citations** are the numbers in its `[n]` and `[1, 2]`
   groups (`ragservice.answer.CITATION` matches them). Its **words** are
   `ragservice.text.terms` of the sentence with the citations removed.
   A sentence with no words (a citation alone) is skipped.
4. At most one issue per sentence, the first that applies:
   - **`invalid_citation`**: any cited number is outside `1..len(sources)`.
   - **`uncited`**: no citations at all.
   - **`unsupported`**: fewer than `min_support` of its distinct words
     appear among the distinct terms of the sources it cites (all of them
     together).
5. Issues come back in the order of the sentences.

### 2. In the API

`POST /answer` returns a new field, `grounded`: `true` when
`check_grounding(answer, sources)` finds no issues, where each source's
text is its heading and content (`f"{heading} {content}"`) in prompt
order. Refusals are grounded.

## Done when

```bash
pytest --assignment a08
pytest
```

Then run it over the dev set's answers. How many of the fake's wrong
answers does it flag? How many right ones?

## Hints

<details>
<summary>Hint 1: reusing the citation regex</summary>

`CITATION.findall(sentence)` returns strings like `"1, 3"`; split on
commas. `CITATION.sub(" ", sentence)` removes them before you take terms.

</details>

<details>
<summary>Hint 2: sets</summary>

Support is `len(words & supported) / len(words)` with both as sets of
terms. Union the cited sources' terms first.

</details>

## Think about it

1. "Alcohol is reimbursed [1]" passes against a source saying "Alcohol is
   not reimbursed" ("not" is a stopword, and even if it weren't, one word
   wouldn't move the ratio much). What kind of check would catch it, and
   what would it cost per answer?
2. Should the API *hide* an ungrounded answer, flag it, or retry with a
   different prompt? Who decides?
