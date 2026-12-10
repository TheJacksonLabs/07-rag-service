"""Exact versus approximate vector search, measured.

    python -m ragservice.vector_bench --rows 20000

Fills a scratch table with random unit vectors, builds an HNSW index, then
runs the same queries three ways and compares: exact search (index off), and
HNSW with different `hnsw.ef_search` values. Reports latency and recall@10:
the share of the true 10 nearest neighbours that the index found.

The vectors are synthetic but shaped like real embeddings (see points()).
The table is dropped at the end.
"""

import argparse
import statistics
import sys
import time

import numpy as np

from ragservice.config import Settings
from ragservice.db import connect

TABLE = "vector_bench"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ragservice.vector_bench")
    parser.add_argument("--rows", type=int, default=20_000)
    parser.add_argument("--dim", type=int, default=512)
    parser.add_argument("--queries", type=int, default=50)
    args = parser.parse_args(argv)

    rng = np.random.default_rng(42)  # same data every run, so runs compare
    # Real embeddings aren't uniformly random: they live near a much
    # lower-dimensional surface (texts vary along far fewer independent
    # directions than 512). So the data is 24-dimensional points projected
    # into `dim` dimensions, plus a little noise. Uniform random vectors
    # would be the worst case for an approximate index, and unrealistic.
    projection = rng.normal(size=(24, args.dim))

    def points(n: int) -> np.ndarray:
        v = rng.normal(size=(n, 24)) @ projection + rng.normal(scale=0.5, size=(n, args.dim))
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)

    data, queries = points(args.rows), points(args.queries)

    with connect(Settings.from_env().database_url) as conn:
        conn.autocommit = True
        conn.execute(f"DROP TABLE IF EXISTS {TABLE}")
        conn.execute(f"CREATE TABLE {TABLE} (id int PRIMARY KEY, embedding vector({args.dim}))")
        start = time.perf_counter()
        with conn.cursor().copy(f"COPY {TABLE} (id, embedding) FROM STDIN WITH (FORMAT BINARY)") as copy:
            copy.set_types(["int4", "vector"])
            for i, v in enumerate(data):
                copy.write_row((i, v))
        print(f"loaded {args.rows} vectors in {time.perf_counter() - start:.1f} s")
        start = time.perf_counter()
        conn.execute(f"CREATE INDEX ON {TABLE} USING hnsw (embedding vector_cosine_ops)")
        print(f"built the HNSW index in {time.perf_counter() - start:.1f} s")
        conn.execute(f"ANALYZE {TABLE}")

        sql = f"SELECT id FROM {TABLE} ORDER BY embedding <=> %s LIMIT 10"

        def run(setup: list[str]) -> tuple[list[set[int]], float]:
            results, times = [], []
            with conn.transaction():
                for s in setup:
                    conn.execute(s)
                for q in queries:
                    t = time.perf_counter()
                    # prepare=False: psycopg prepares a query it sees often,
                    # and Postgres would keep reusing the plan made under
                    # the first run's settings (index off) for every run.
                    results.append({r["id"] for r in conn.execute(sql, (q,), prepare=False)})
                    times.append((time.perf_counter() - t) * 1000)
            return results, statistics.median(times)

        exact, exact_ms = run(["SET LOCAL enable_indexscan = off"])
        print(f"\n{'method':<22}{'median ms':>10}{'recall@10':>11}")
        print(f"{'exact (no index)':<22}{exact_ms:>10.2f}{1.0:>11.3f}")
        for ef in (10, 40, 100, 200):
            found, ms = run([f"SET LOCAL hnsw.ef_search = {ef}"])
            recall = sum(len(f & e) for f, e in zip(found, exact)) / (10 * len(exact))
            print(f"{f'hnsw ef_search={ef}':<22}{ms:>10.2f}{recall:>11.3f}")
        conn.execute(f"DROP TABLE {TABLE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
