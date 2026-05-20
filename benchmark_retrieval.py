"""Benchmark the RFP knowledge base retrieval pipeline.

This script measures:
  - vectorstore.search() latency
  - reranker.rerank() latency
  - end-to-end query latency

Usage:
  python benchmark_retrieval.py --query "data security policy"
  python benchmark_retrieval.py --repeat 5 --queries-file queries.txt
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from core import config, reranker, vectorstore

DEFAULT_QUERIES = [
    "data security policy",
    "supplier due diligence requirements",
    "project delivery timeline",
    "ISO 27001 compliance",
    "software maintenance warranty",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark RFP knowledge base retrieval speed."
    )
    parser.add_argument(
        "--query",
        type=str,
        help="Single query to benchmark."
    )
    parser.add_argument(
        "--queries-file",
        type=Path,
        help="Path to a text file containing one query per line."
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=3,
        help="Number of times to repeat each query for timing statistics."
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=5,
        help="Number of top results to request from the reranker."
    )
    parser.add_argument(
        "--no-warmup",
        action="store_true",
        help="Skip the warmup query before benchmarking."
    )
    return parser.parse_args()


def load_components() -> None:
    print("Loading vector store and reranker models...")
    ok = vectorstore.load()
    if not ok or not vectorstore.is_ready():
        raise RuntimeError("Failed to load vector store. Check the logs and ensure the database is indexed.")

    ok2 = reranker.preload()
    if not ok2:
        print("Warning: reranker preload failed; rerank may load on demand or fall back.")

    status = vectorstore.status()
    print(f"DB ready: {status.ready}")
    print(f"Indexed chunks: {status.chunk_count}")
    print(f"Embedding model: {status.embedding_model}")
    print(f"DB path: {status.db_path}\n")


def load_queries(args: argparse.Namespace) -> list[str]:
    if args.query:
        return [args.query.strip()]
    if args.queries_file:
        if not args.queries_file.exists():
            raise FileNotFoundError(f"Queries file not found: {args.queries_file}")
        return [line.strip() for line in args.queries_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    return DEFAULT_QUERIES


def benchmark_query(query: str, top_n: int) -> dict[str, float]:
    search_t0 = time.perf_counter()
    raw_hits = vectorstore.search(vectorstore.make_query_variants(query), top_n=top_n)
    search_dt = time.perf_counter() - search_t0

    rerank_t0 = time.perf_counter()
    reranked_hits = reranker.rerank(
        query=query,
        results=raw_hits,
        top_n=top_n,
        instruction=config.RERANK_INSTRUCTION,
    )
    rerank_dt = time.perf_counter() - rerank_t0

    return {
        "search_ms": search_dt * 1000,
        "rerank_ms": rerank_dt * 1000,
        "total_ms": (search_dt + rerank_dt) * 1000,
        "hits": len(reranked_hits),
    }


def summarize_timings(name: str, values: list[float]) -> str:
    return (
        f"{name}: mean={statistics.mean(values):.1f}ms  "
        f"median={statistics.median(values):.1f}ms  "
        f"min={min(values):.1f}ms  "
        f"max={max(values):.1f}ms"
    )


def main() -> None:
    args = parse_args()
    queries = load_queries(args)

    load_components()

    if not args.no_warmup and queries:
        print("Running warmup query...")
        benchmark_query(queries[0], args.top_n)
        print("Warmup complete. Starting benchmark...\n")

    for query in queries:
        search_times = []
        rerank_times = []
        total_times = []

        print(f"Query: {query}")
        for i in range(1, args.repeat + 1):
            result = benchmark_query(query, args.top_n)
            search_times.append(result["search_ms"])
            rerank_times.append(result["rerank_ms"])
            total_times.append(result["total_ms"])
            print(
                f"  run {i}/{args.repeat}: search={result['search_ms']:.1f}ms rerank={result['rerank_ms']:.1f}ms total={result['total_ms']:.1f}ms hits={result['hits']}"
            )

        print("  " + summarize_timings("Search", search_times))
        print("  " + summarize_timings("Rerank", rerank_times))
        print("  " + summarize_timings("Total", total_times))
        print()


if __name__ == "__main__":
    main()
