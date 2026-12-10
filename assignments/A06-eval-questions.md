# Assignment 06: Write Your Own Eval Questions

**Goal:** write 12 or more new eval questions for the Larkspur corpus,
labelled well enough that the tests (and later, your experiments) can
trust them.

**Time:** about 1.5 hours (day 152, after lesson 06).
**Start from:** `git checkout -b a06 lesson-06`

## Why

Writing questions is the skill. The code in lessons 06 and 07 is small; the
judgement about *what to ask* and *what counts as found* is what makes an
eval worth anything. Doing it yourself also means reading the corpus with
a user's eyes, which is exactly how you find what your search can't do.

## The task

Create `eval/mine.jsonl` in the same format as `eval/dev.jsonl`.

1. At least **12** questions, ids starting with `mine-`.
2. `python -m ragservice.evals check eval/mine.jsonl` reports no errors.
3. **Variety:** at least four categories besides `unanswerable`; at least
   **two paraphrase** questions (worded unlike the document); at least
   **one identifier** question; at least **two unanswerable** questions.
4. **Spread:** evidence from at least **8 documents** in at least **4
   folders** (`handbook`, `engineering`, `runbooks`, `product`,
   `postmortems`, `faq`).
5. At least one question needs **two facts** (two evidence items).
6. **New:** no question identical to a dev question, and at least 8
   evidence quotes that don't appear in the dev set.
7. **Specific quotes:** each quote is at least 8 characters and appears
   **exactly once** in each listed source document.

## Done when

```bash
pytest --assignment a06
pytest
```

Then run your questions through search and look at what fails:

```python
# in a Python shell, as at the end of lesson 06, for each of your questions
```

(Lesson 07's `retrieval` command makes this one line.)

## Hints

<details>
<summary>Hint 1: finding good quotes</summary>

Open the document, find the sentence that answers the question, and pick
the shortest phrase that *only* that sentence could contain: usually the
number or name plus a word or two around it. Then search the document for
it to make sure it appears once.

</details>

<details>
<summary>Hint 2: paraphrase questions</summary>

Ask the way a new employee would, without the document in front of them:
"Is there free food at the office?" rather than "What days is lunch
catered?". Then check the question shares few words with the answer.

</details>

<details>
<summary>Hint 3: unanswerable but plausible</summary>

Pick a topic next to something the corpus covers: an office it doesn't
have, a benefit it doesn't mention, a service that doesn't exist. Then
search the corpus to make sure the answer really isn't there.

</details>

## Think about it

1. Which of your questions do you expect hybrid search to miss? Write the
   prediction down before lesson 07, then check.
2. Two of your questions are about the same document. Does that make the
   set better or worse at its job?
