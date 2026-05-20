"""
Benchmark retrieval speed/quality profiles against the running API.

Usage:
    python scripts/benchmark_profiles.py --base-url http://127.0.0.1:8000 --runs 2
"""

from __future__ import annotations

import argparse
import statistics
import time
from dataclasses import dataclass

import httpx


@dataclass
class BenchmarkResult:
    profile_name: str
    avg_total_ms: float
    avg_retrieval_ms: float
    avg_rerank_ms: float
    avg_top_score: float
    ok_ratio: float


PROFILE_UPDATES = {
    "fast": {
        "QUERY_VARIANT_MODE": "minimal",
        "VECTOR_FETCH_PER_QUERY": "6",
        "RERANK_POOL_MULTIPLIER": "3",
        "RETRIEVAL_ENABLE_RESCUE": "false",
    },
    "balanced": {
        "QUERY_VARIANT_MODE": "minimal",
        "VECTOR_FETCH_PER_QUERY": "8",
        "RERANK_POOL_MULTIPLIER": "5",
        "RETRIEVAL_ENABLE_RESCUE": "true",
        "RETRIEVAL_RESCUE_TOPN_MULTIPLIER": "2",
    },
    "quality": {
        "QUERY_VARIANT_MODE": "full",
        "VECTOR_FETCH_PER_QUERY": "10",
        "RERANK_POOL_MULTIPLIER": "6",
        "RETRIEVAL_ENABLE_RESCUE": "true",
        "RETRIEVAL_RESCUE_TOPN_MULTIPLIER": "2",
    },
}


DEFAULT_QUERIES = [
    "offshore operations partner capabilities",
    "security and compliance certifications",
    "pricing model for managed services",
    "team skills and experience for offshore delivery",
]


def _post_json(client: httpx.Client, url: str, payload: dict) -> dict:
    response = client.post(url, json=payload, timeout=120.0)
    response.raise_for_status()
    return response.json()


def _put_json(client: httpx.Client, url: str, payload: dict) -> dict:
    response = client.put(url, json=payload, timeout=120.0)
    response.raise_for_status()
    return response.json()


def _run_profile(client: httpx.Client, base_url: str, profile_name: str, runs: int) -> BenchmarkResult:
    _put_json(client, f"{base_url}/api/config", {"updates": PROFILE_UPDATES[profile_name]})
    _post_json(client, f"{base_url}/api/config/restart-all", {})
    time.sleep(3)

    total_ms_values: list[float] = []
    retrieval_ms_values: list[float] = []
    rerank_ms_values: list[float] = []
    top_score_values: list[float] = []
    statuses: list[str] = []

    for _ in range(runs):
        for query in DEFAULT_QUERIES:
            result = _post_json(
                client,
                f"{base_url}/api/search",
                {"query": query, "max_results": 5},
            )
            metadata = result.get("metadata", {})
            total_ms_values.append(float(metadata.get("total_ms", 0.0)))
            retrieval_ms_values.append(float(metadata.get("retrieval_ms", 0.0)))
            rerank_ms_values.append(float(metadata.get("rerank_ms", 0.0)))
            top_score_values.append(float(metadata.get("top_score", 0.0)))
            statuses.append(result.get("status", "unknown"))

    ok_count = sum(1 for status in statuses if status == "ok")
    total_count = len(statuses) if statuses else 1
    return BenchmarkResult(
        profile_name=profile_name,
        avg_total_ms=round(statistics.mean(total_ms_values), 2) if total_ms_values else 0.0,
        avg_retrieval_ms=round(statistics.mean(retrieval_ms_values), 2) if retrieval_ms_values else 0.0,
        avg_rerank_ms=round(statistics.mean(rerank_ms_values), 2) if rerank_ms_values else 0.0,
        avg_top_score=round(statistics.mean(top_score_values), 4) if top_score_values else 0.0,
        ok_ratio=round(ok_count / total_count, 4),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark retrieval profiles.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()

    with httpx.Client() as client:
        results: list[BenchmarkResult] = []
        for profile_name in ("fast", "balanced", "quality"):
            result = _run_profile(client, args.base_url, profile_name, args.runs)
            results.append(result)

    print("profile,avg_total_ms,avg_retrieval_ms,avg_rerank_ms,avg_top_score,ok_ratio")
    for result in results:
        print(
            f"{result.profile_name},{result.avg_total_ms},{result.avg_retrieval_ms},"
            f"{result.avg_rerank_ms},{result.avg_top_score},{result.ok_ratio}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
