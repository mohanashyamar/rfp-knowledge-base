"""Jina cloud reranking."""

from __future__ import annotations

from core import config
from core.inference.cloud_gate import cloud_provider_error


def jina_rerank(query: str, results: list, top_n: int, instruction: str) -> list:
    import httpx
    if not config.JINA_API_KEY:
        raise cloud_provider_error("Jina rerank", "JINA_API_KEY is missing")
    try:
        response = httpx.post(
            "https://api.jina.ai/v1/rerank",
            headers={
                "Authorization": f"Bearer {config.JINA_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.JINA_RERANK_MODEL,
                "query": f"{instruction} {query}",
                "documents": [item.document for item in results],
                "top_n": min(top_n, len(results)),
            },
            timeout=60.0,
        )
        response.raise_for_status()
        payload = response.json()
        ranked_results = payload.get("results", [])
        if not ranked_results:
            raise ValueError("No rerank results returned by Jina.")
        for row in ranked_results:
            index = int(row.get("index", -1))
            if 0 <= index < len(results):
                score = float(row.get("relevance_score", 0.0))
                results[index].rerank_score = round(max(0.0, min(1.0, score)), 4)
        results.sort(key=lambda item: item.rerank_score, reverse=True)
        return results[:top_n]
    except Exception as err:
        raise cloud_provider_error("Jina rerank", err) from err
