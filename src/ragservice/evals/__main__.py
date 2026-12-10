"""The eval command line.

    python -m ragservice.evals check eval/dev.jsonl
"""

import argparse
import sys
from collections import Counter

from ragservice.corpus import load_corpus
from ragservice.evals.dataset import load_eval_set, validate


def check(args) -> int:
    items = load_eval_set(args.path)
    errors = validate(items, load_corpus())
    for e in errors:
        print(f"ERROR {e}")
    by_category = Counter(i.category for i in items)
    print(f"{len(items)} questions, {sum(i.answerable for i in items)} answerable")
    for category, n in sorted(by_category.items()):
        print(f"  {category:<14}{n:>3}")
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.evals")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="validate an eval set against the corpus")
    p.add_argument("path")
    p.set_defaults(func=check)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
