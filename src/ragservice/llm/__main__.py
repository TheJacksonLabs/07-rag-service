"""Ask the LLM a question from the command line.

    python -m ragservice.llm "What is the meal limit when travelling?"
    python -m ragservice.llm --source corpus/handbook/expenses.md "What is the meal limit when travelling?"

Each --source file is put in the prompt as a numbered source: retrieval by
hand. The answer streams as it's generated, then the usage and cost print.
"""

import argparse
import sys
from pathlib import Path

from ragservice.config import Settings
from ragservice.corpus import load_document
from ragservice.llm import Completion, Message, TextDelta, make_llm
from ragservice.llm.pricing import cost_usd
from ragservice.prompt import SYSTEM_PROMPT, render_source, render_user_message


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.llm")
    parser.add_argument("question")
    parser.add_argument("--source", action="append", default=[], help="a document to include as a source")
    parser.add_argument("--max-tokens", type=int, default=1024)
    args = parser.parse_args(argv)

    sources = []
    for i, path in enumerate(args.source, start=1):
        doc = load_document(Path(path), Path(path).parent)
        sources.append(render_source(i, doc.title, path, doc.text))
    messages = [Message("user", render_user_message(args.question, sources))]

    llm = make_llm(Settings.from_env())
    final: Completion | None = None
    for event in llm.stream(SYSTEM_PROMPT, messages, args.max_tokens):
        if isinstance(event, TextDelta):
            print(event.text, end="", flush=True)
        else:
            final = event
    assert final is not None
    u = final.usage
    print(
        f"\n\n[{llm.name}: {final.model}] stop={final.stop_reason} "
        f"input={u.input_tokens} output={u.output_tokens} tokens, "
        f"cost=${cost_usd(final.model, u):.6f}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
