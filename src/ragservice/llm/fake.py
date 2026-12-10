"""A deterministic stand-in for an LLM, for tests and offline work.

It's an *extractive* answerer: it reads the sources in the prompt, picks the
sentence that best matches the question, and returns it with a citation.
If no sentence covers enough of the question, it refuses, exactly like the
system prompt tells a real model to.

That makes it a useful fake, not just a stub:

- It's deterministic: same prompt, same answer, every time.
- It's honest: it can only answer from the context you retrieved, so bad
  retrieval gives bad answers. A real model would paper over some retrieval
  mistakes with general knowledge; the fake can't, which makes retrieval
  problems visible.
- It reports token usage and cost like a real provider, using the same
  estimates you'd use for budgeting, priced as the model it stands in for.

What it can't do: reason, combine facts from two places, or rephrase. Keep
that in mind when you read eval numbers produced with it.
"""

import math
import re
from collections import Counter
from collections.abc import Iterator

from ragservice import text as textlib
from ragservice.llm.base import Completion, Message, TextDelta, Usage
from ragservice.llm.tokens import CHARS_PER_TOKEN, estimate_request_tokens, estimate_tokens
from ragservice.prompt import REFUSAL

SOURCE = re.compile(r'<source id="(\d+)"[^>]*>\n(.*?)\n</source>', re.DOTALL)
QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.DOTALL)

# The weighted share of the question's terms the best sentence must contain.
# Below this, the fake says it doesn't know.
MIN_COVERAGE = 0.5


class FakeLLM:
    name = "fake"

    def __init__(self, model: str = "claude-opus-5-5"):
        # The model this fake stands in for; usage is priced as that model.
        self.model = model

    def complete(self, system: str, messages: list[Message], max_tokens: int) -> Completion:
        answer = self.answer(messages[-1].content if messages else "")
        stop_reason = "end_turn"
        if estimate_tokens(answer) > max_tokens:
            # Like a real model hitting max_tokens: the answer is cut off.
            answer = answer[: max_tokens * CHARS_PER_TOKEN]
            stop_reason = "max_tokens"
        usage = Usage(
            input_tokens=self.count_tokens(system, messages),
            output_tokens=estimate_tokens(answer),
        )
        return Completion(text=answer, model=self.model, usage=usage, stop_reason=stop_reason)

    def stream(self, system: str, messages: list[Message], max_tokens: int) -> Iterator[TextDelta | Completion]:
        completion = self.complete(system, messages, max_tokens)
        # A real stream arrives a few tokens at a time; word by word is close.
        for piece in re.findall(r"\S+\s*", completion.text):
            yield TextDelta(piece)
        yield completion

    def count_tokens(self, system: str, messages: list[Message]) -> int:
        return estimate_request_tokens(system, [m.content for m in messages])

    def answer(self, user_message: str) -> str:
        """Pick the best-supported sentence from the sources, or refuse."""
        sources = SOURCE.findall(user_message)
        q = QUESTION.search(user_message)
        question = q.group(1) if q else SOURCE.sub("", user_message)
        question_terms = set(textlib.terms(question))
        if not sources or not question_terms:
            return REFUSAL

        candidates = []  # (source id, sentence, its terms)
        for source_id, body in sources:
            for sentence in textlib.sentences(body):
                sentence_terms = set(textlib.terms(sentence))
                if len(sentence_terms) >= 2:
                    candidates.append((source_id, sentence, sentence_terms))
        if not candidates:
            return REFUSAL

        # Weight each question term by how rare it is among the candidate
        # sentences (inverse document frequency, computed on the fly): a
        # match on "chargeback" says more than a match on "policy". A term
        # that appears nowhere in the sources gets the highest weight, so a
        # question about something the sources never mention scores low.
        n = len(candidates)
        df = Counter(t for _, _, ts in candidates for t in ts & question_terms)
        weight = {t: math.log(1 + n / df[t]) if df[t] else math.log(1 + n) for t in question_terms}
        total = sum(weight.values())

        def score(c) -> float:
            return sum(weight[t] for t in c[2] & question_terms)

        # max() keeps the first of equal scores: earlier sources (the better
        # ranked ones) and earlier sentences win ties, deterministically.
        best = max(candidates, key=score)
        if score(best) / total < MIN_COVERAGE:
            return REFUSAL
        return f"{best[1]} [{best[0]}]"
