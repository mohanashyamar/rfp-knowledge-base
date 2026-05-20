"""Gemini cloud embeddings."""

from __future__ import annotations

from core import config

QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\n"
    "Query: "
)


def embed_gemini(texts: list[str], is_query: bool, gemini_model: str) -> list[list[float]]:
    import httpx
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{gemini_model}:batchEmbedContents?key={config.GEMINI_API_KEY}"
    )
    requests_payload: list[dict] = []
    for text in texts:
        payload_text = QWEN3_QUERY_INSTRUCTION + text if is_query else text
        requests_payload.append({
            "model": f"models/{gemini_model}",
            "content": {"parts": [{"text": payload_text}]},
            "taskType": "RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT",
        })
    resp = httpx.post(
        url,
        headers={"Content-Type": "application/json"},
        json={"requests": requests_payload},
        timeout=120.0,
    )
    resp.raise_for_status()
    body = resp.json()
    vectors = [item.get("values", []) for item in body.get("embeddings", [])]
    if len(vectors) != len(texts):
        raise RuntimeError("Gemini embedding response count mismatch.")
    normalized: list[list[float]] = []
    for vector in vectors:
        arr = [float(value) for value in vector]
        norm = sum(value * value for value in arr) ** 0.5
        if norm > 0:
            arr = [value / norm for value in arr]
        normalized.append(arr)
    return normalized
