"""Search the corpus with whole-document embeddings, in memory.

    python -m ragservice.embeddings "how many vacation days do I get"
    python -m ragservice.embeddings --compare "vacation" "PTO" "parental leave"
    python -m ragservice.embeddings --chunker markdown "how many vacation days do I get"   (lesson 03)
"""

import argparse
import sys
import time

from ragservice.chunking import CHUNKERS, chunk_corpus, get_chunker
from ragservice.config import Settings
from ragservice.corpus import load_corpus
from ragservice.embeddings import cosine, make_embedder
from ragservice.memory_index import InMemoryIndex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.embeddings")
    parser.add_argument("texts", nargs="+")
    parser.add_argument("--compare", action="store_true", help="print the similarity of every pair of texts")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--chunker", choices=list(CHUNKERS), default="whole", help="search chunks instead of whole documents")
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
    chunks = chunk_corpus(docs, get_chunker(args.chunker))
    index.add([c.id for c in chunks], [c.embed_text() for c in chunks])
    took = (time.perf_counter() - start) * 1000
    print(f"embedded {len(chunks)} chunks ({args.chunker}) in {took:.0f} ms with {embedder.name}\n", file=sys.stderr)
    by_id = {c.id: c for c in chunks}
    for hit in index.search(" ".join(args.texts), k=args.k):
        heading = by_id[hit.id].heading
        print(f"{hit.score:6.3f}  {hit.id}" + (f"  ({heading})" if heading else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
