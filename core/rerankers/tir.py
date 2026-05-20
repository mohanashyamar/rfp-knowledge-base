"""TIR cloud reranking."""

from __future__ import annotations

from core import config
from core.inference.cloud_gate import cloud_provider_error
from core.logger import log


def tir_rerank(query: str, results: list, top_n: int, instruction: str) -> list:
    import httpx
    try:
        base_url = config.TIR_RERANKER_URL.replace("/v1", "").rstrip("/")
        target_url = f"{base_url}/v1/models/{config.RERANKER_MODEL}:predict"
        full_query = instruction + query
        resp = httpx.post(
            target_url,
            headers={
                "Authorization": f"Bearer {config.TIR_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "queries": [full_query],
                "passages": [r.document for r in results],
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json().get("embeddings", {})
        scores = data.get("scores", [])
        if scores and len(scores) > 0:
            query_scores = scores[0]
            for idx, r in enumerate(results):
                r.rerank_score = round(float(query_scores[idx]), 4)
        else:
            raise ValueError("No scores returned from NV-Embed predict endpoint.")
        results.sort(key=lambda r: r.rerank_score, reverse=True)
        log.debug(f"[reranker] TIR scored {len(results)} candidates, top={results[0].rerank_score:.3f}")
        return results[:top_n]
    except Exception as e:
        raise cloud_provider_error("TIR rerank", e) from e
