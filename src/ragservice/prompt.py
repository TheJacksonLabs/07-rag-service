"""The prompt the LLM sees when it answers a question.

The structure is the same for every provider: instructions in the system
prompt, then the retrieved sources and the question in the user message.
Sources are wrapped in tags with a number, so the model can cite them as
[1], [2], and so the service can map those numbers back to documents.
"""

from html import escape

REFUSAL = "I don't know based on the provided documents."

SYSTEM_PROMPT = f"""You answer questions from employees of Larkspur, a payments company, using \
excerpts from Larkspur's internal documents.

Rules:
- Answer only from the sources in the user's message. Do not use outside knowledge.
- After each sentence that uses a source, cite it with its number in square brackets, like [2].
- If the sources do not contain the answer, reply with exactly: {REFUSAL}
- If two sources disagree, prefer the most recently updated one and say so.
- Be brief: one to three sentences. Quote numbers, names and limits exactly as written."""


def render_source(n: int, title: str, source: str, text: str) -> str:
    # Attribute values are escaped: a title containing a quote must not be
    # able to end the attribute (or the tag) early.
    return f'<source id="{n}" title="{escape(title)}" path="{escape(source)}">\n{text.strip()}\n</source>'


def render_user_message(question: str, rendered_sources: list[str]) -> str:
    parts = [*rendered_sources, f"<question>\n{question.strip()}\n</question>"]
    return "\n\n".join(parts)
