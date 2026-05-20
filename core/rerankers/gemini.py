"""Gemini cloud reranking."""

from __future__ import annotations

import json
import re

from core import config
from core.inference.cloud_gate import cloud_provider_error


def _extract_json_object(raw_text: str) -> dict | None:
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", raw_text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def gemini_rerank(query: str, results: list, top_n: int, instruction: str) -> list:
    import httpx
    if not config.GEMINI_API_KEY:
        raise cloud_provider_error("Gemini rerank", "GEMINI_API_KEY is missing")
    model_name = config.GEMINI_RERANK_MODEL
    endpoint = "https://generativelanguage.googleapis.com/v1beta/openai/v1/chat/completions"
    compact_docs = [{"index": index, "document": item.document[:3000]} for index, item in enumerate(results)]
    prompt = (
        "You are a strict reranker.\n"
        "Given one query and a list of candidate documents, assign each candidate a relevance score from 0.0 to 1.0.\n"
        'Return ONLY valid JSON object in this exact schema:\n'
        '{"scores":[{"index":0,"score":0.0}]}\n'
        "No explanation.\n\n"
        f"Instruct: {instruction}\n"
        f"Query: {query}\n"
        f"Candidates: {json.dumps(compact_docs, ensure_ascii=False)}"
    )
    try:
        response = httpx.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {config.GEMINI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model_name,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            },
            timeout=60.0,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content or "")
        if not parsed:
            raise ValueError("Gemini rerank response did not contain valid JSON scores.")
        raw_scores = parsed.get("scores", [])
        score_by_index = {
            int(item["index"]): float(item["score"])
            for item in raw_scores
            if "index" in item and "score" in item
        }
        if not score_by_index:
            raise ValueError("Gemini rerank response did not include score entries.")
        for idx, item in enumerate(results):
            score = score_by_index.get(idx, 0.0)
            item.rerank_score = round(max(0.0, min(1.0, score)), 4)
        results.sort(key=lambda item: item.rerank_score, reverse=True)
        return results[:top_n]
    except Exception as err:
        raise cloud_provider_error("Gemini rerank", err) from err
