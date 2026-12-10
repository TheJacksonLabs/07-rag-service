"""The eval command line.

    python -m ragservice.evals check eval/dev.jsonl
    python -m ragservice.evals retrieval eval/dev.jsonl --variant hybrid --failures
    python -m ragservice.evals compare eval/dev.jsonl vector keyword hybrid hybrid+rerank
    python -m ragservice.evals variants
    python -m ragservice.evals answers eval/dev.jsonl --variant hybrid+rerank --max-context-tokens 1500 --show
"""

import argparse
import sys
from collections import Counter

from ragservice.config import Settings
from ragservice.corpus import load_corpus
from ragservice.db import connect
from ragservice.embeddings import make_embedder
from ragservice.evals.answers import run_answers
from ragservice.evals.dataset import load_eval_set, validate
from ragservice.evals.runner import RunResult, Variant, run_retrieval
from ragservice.ingest import IngestError, delete_collection, ingest_documents
from ragservice.llm import make_llm
from ragservice.rerank import make_reranker
from ragservice.search import SearchConfig

# Collections the variants use: name -> (chunker, max_tokens). Missing ones
# are ingested on first use (idempotent, so it's cheap to check every time).
COLLECTIONS = {
    "default": ("markdown", 300),
    "whole": ("whole", 300),
    "fixed200": ("fixed", 200),
    "fixed100": ("fixed", 100),
    "md120": ("markdown", 120),
}

VARIANTS = {
    v.name: v
    for v in [
        Variant("vector", "default", SearchConfig(mode="vector")),
        Variant("keyword", "default", SearchConfig(mode="keyword")),
        Variant("hybrid", "default", SearchConfig(mode="hybrid")),
        Variant("hybrid+rerank", "default", SearchConfig(mode="hybrid", rerank=True)),
        Variant("vector+rerank", "default", SearchConfig(mode="vector", rerank=True)),
        Variant("whole/vector", "whole", SearchConfig(mode="vector")),
        Variant("whole/hybrid+rerank", "whole", SearchConfig(mode="hybrid", rerank=True)),
        Variant("fixed200/vector", "fixed200", SearchConfig(mode="vector")),
        Variant("fixed200/hybrid+rerank", "fixed200", SearchConfig(mode="hybrid", rerank=True)),
        Variant("fixed100/hybrid+rerank", "fixed100", SearchConfig(mode="hybrid", rerank=True)),
        Variant("md120/hybrid+rerank", "md120", SearchConfig(mode="hybrid", rerank=True)),
        Variant("hybrid+rerank/k3", "default", SearchConfig(mode="hybrid", rerank=True, k=3)),
        Variant("hybrid+rerank/k10", "default", SearchConfig(mode="hybrid", rerank=True, k=10)),
    ]
}

METRICS = ["recall", "mrr", "ndcg", "budget_recall", "context_tokens"]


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


def _run(args, names: list[str]) -> list[RunResult]:
    settings = Settings.from_env()
    embedder = make_embedder(settings)
    reranker = make_reranker(settings.reranker, make_llm(settings))
    items = load_eval_set(args.path)
    runs = []
    with connect(settings.database_url) as conn:
        conn.autocommit = True
        docs = None
        for name in names:
            if name not in VARIANTS:
                sys.exit(f"unknown variant {name!r}; see: python -m ragservice.evals variants")
            variant = VARIANTS[name]
            chunker, max_tokens = COLLECTIONS[variant.collection]
            docs = docs or load_corpus(settings.corpus_dir)
            try:
                ingest_documents(conn, docs, embedder, variant.collection, chunker, max_tokens, prune=True)
            except IngestError:
                # Built by an older embedder version: eval collections are
                # disposable, so rebuild it.
                delete_collection(conn, variant.collection)
                ingest_documents(conn, docs, embedder, variant.collection, chunker, max_tokens, prune=True)
            runs.append(run_retrieval(conn, embedder, items, variant, reranker, budget=args.budget))
    return runs


def _row(label: str, run: RunResult) -> str:
    return (
        f"{label:<26}{run.mean('recall'):>8.3f}{run.mean('mrr'):>8.3f}{run.mean('ndcg'):>8.3f}"
        f"{run.mean('budget_recall'):>9.3f}{run.mean('context_tokens'):>9.0f}"
    )


HEADER = f"{'variant':<26}{'R@k':>8}{'MRR':>8}{'nDCG':>8}{'R@budget':>9}{'tokens':>9}"


def retrieval(args) -> int:
    (run,) = _run(args, [args.variant])
    print(f"{len(run.scores)} answerable questions, k={run.k}, budget={run.budget} tokens\n")
    print(HEADER)
    print(_row(run.variant.name, run))
    print("\nrecall by category:")
    for category, value in run.by_category("recall").items():
        print(f"  {category:<14}{value:.3f}")
    if args.failures:
        print("\nfailures (not all evidence in the top k):")
        items = {i.id: i for i in load_eval_set(args.path)}
        for s in run.failures():
            item = items[s.item_id]
            print(f"\n  {s.item_id} [{s.category}] {item.question}")
            print(f"    wanted: {'; '.join(f'{e.quote!r} in {e.sources[0]}' for e in item.evidence)}")
            for r in s.results:
                print(f"    got:    {r.source} ({r.heading})")
    return 0


def compare(args) -> int:
    runs = _run(args, args.variants)
    print(f"{len(runs[0].scores)} answerable questions, budget={runs[0].budget} tokens\n")
    print(HEADER)
    for run in runs:
        print(_row(run.variant.name, run))
    return 0


def answers(args) -> int:
    settings = Settings.from_env()
    embedder, llm = make_embedder(settings), make_llm(settings)
    reranker = make_reranker(settings.reranker, llm)
    variant = VARIANTS[args.variant]
    with connect(settings.database_url) as conn:
        conn.autocommit = True
        chunker, max_tokens = COLLECTIONS[variant.collection]
        ingest_documents(conn, load_corpus(settings.corpus_dir), embedder, variant.collection, chunker, max_tokens, prune=True)
        run = run_answers(conn, embedder, llm, load_eval_set(args.path), variant, reranker, args.max_context_tokens)
    print(f"{len(run.scores)} questions, {args.variant}, max_context_tokens={args.max_context_tokens}, LLM: {llm.name} ({llm.model})\n")
    for key, value in run.summary().items():
        print(f"  {key:<22}{value:>10.4f}" if isinstance(value, float) else f"  {key:<22}{value:>10}")
    if args.show:
        print("\nwrong answers, false refusals and false answers:")
        for s in run.scores:
            if (s.answerable and s.correct < 1) or not s.refusal_ok:
                print(f"  {s.item_id} [{s.category}] {s.answer[:150]}")
    return 0


def variants(args) -> int:
    for v in VARIANTS.values():
        chunker, max_tokens = COLLECTIONS[v.collection]
        c = v.config
        print(f"{v.name:<26} {chunker}({max_tokens}) {c.mode} k={c.k}{' rerank' if c.rerank else ''}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.evals")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="validate an eval set against the corpus")
    p.add_argument("path")
    p.set_defaults(func=check)
    p = sub.add_parser("retrieval", help="score one search variant")
    p.add_argument("path")
    p.add_argument("--variant", default="hybrid")
    p.add_argument("--budget", type=int, default=600, help="token budget for R@budget")
    p.add_argument("--failures", action="store_true", help="list the questions it got wrong")
    p.set_defaults(func=retrieval)
    p = sub.add_parser("compare", help="score several variants side by side")
    p.add_argument("path")
    p.add_argument("variants", nargs="+")
    p.add_argument("--budget", type=int, default=600)
    p.set_defaults(func=compare)
    p = sub.add_parser("answers", help="answer every question and score the answers")
    p.add_argument("path")
    p.add_argument("--variant", default="hybrid+rerank")
    p.add_argument("--max-context-tokens", type=int, default=1500)
    p.add_argument("--show", action="store_true", help="print the answers it got wrong")
    p.set_defaults(func=answers)
    p = sub.add_parser("variants", help="list the named variants")
    p.set_defaults(func=variants)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
