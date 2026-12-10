"""Search the corpus with whole-document embeddings, in memory.

    python -m ragservice.embeddings "how many vacation days do I get"
    python -m ragservice.embeddings --compare "vacation" "PTO" "parental leave"
"""

import argparse
import sys
import time

from ragservice.config import Settings
from ragservice.corpus import load_corpus
from ragservice.embeddings import cosine, make_embedder
from ragservice.memory_index import InMemoryIndex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.embeddings")
    parser.add_argument("texts", nargs="+")
    parser.add_argument("--compare", action="store_true", help="print the similarity of every pair of texts")
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args(argv)

    embedder = make_embedder(Settings.from_env())
    if args.compare:
        vectors = embedder.embed(args.texts)
        for i, a in enumerate(args.texts):
            for j in range(i + 1, len(args.texts)):
                print(f"{cosine(vectors[i], vectors[j]):6.3f}  {a!r} ~ {args.texts[j]!r}")
        return 0

    docs = load_corpus()
    index = InMemoryIndex(embedder)
    start = time.perf_counter()
    index.add([d.source for d in docs], [f"{d.title}\n{d.text}" for d in docs])
    took = (time.perf_counter() - start) * 1000
    print(f"embedded {len(docs)} documents in {took:.0f} ms with {embedder.name}\n", file=sys.stderr)
    for hit in index.search(" ".join(args.texts), k=args.k):
        print(f"{hit.score:6.3f}  {hit.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
