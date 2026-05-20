"""
Local BGE retrieval presets (shared contract with UI preset buttons).
"""

from __future__ import annotations

PRESET_RECOMMENDED = "recommended"
PRESET_HIGHER_ACCURACY = "higher_accuracy"

_BGE_SMALL = "BAAI/bge-small-en-v1.5"
_BGE_BASE = "BAAI/bge-base-en-v1.5"
_BGE_RERANKER = "BAAI/bge-reranker-base"

_SHARED_TUNING: dict[str, str] = {
    "VECTOR_FETCH_PER_QUERY": "10",
    "RERANK_POOL_MULTIPLIER": "4",
    "INGEST_CHUNK_SIZE_TOKENS": "512",
    "INGEST_CHUNK_OVERLAP_TOKENS": "50",
    "QUERY_VARIANT_MODE": "smart",
    "RETRIEVAL_ENABLE_RESCUE": "false",
    "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.45",
    "CROSS_ENCODER_LOGIT_BIAS": "0.25",
    "CLOUD_INFERENCE_ENABLED": "false",
    "TIR_ENABLED": "false",
    "GEMINI_ENABLE_DEMO": "false",
    "EMBEDDING_PROVIDER": "local",
    "RERANK_PROVIDER": "local",
    "LOCAL_EMBEDDING_FAMILY": "bge",
    "LOCAL_RERANKER_BACKEND": "cross_encoder",
}

RECOMMENDED_UPDATES: dict[str, str] = {
    **_SHARED_TUNING,
    "RETRIEVAL_PRESET": PRESET_RECOMMENDED,
    "EMBEDDING_MODEL": _BGE_SMALL,
    "RERANKER_MODEL": _BGE_RERANKER,
}

HIGHER_ACCURACY_UPDATES: dict[str, str] = {
    **_SHARED_TUNING,
    "RETRIEVAL_PRESET": PRESET_HIGHER_ACCURACY,
    "EMBEDDING_MODEL": _BGE_BASE,
    "RERANKER_MODEL": _BGE_RERANKER,
    "QUERY_VARIANT_MODE": "smart",
}


def apply_preset_to_updates(preset: str) -> dict[str, str]:
    """Return env key updates for the given preset id."""
    if preset == PRESET_HIGHER_ACCURACY:
        return dict(HIGHER_ACCURACY_UPDATES)
    return dict(RECOMMENDED_UPDATES)


TUNING_STRICT: dict[str, str] = {
    "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.65",
    "CROSS_ENCODER_LOGIT_BIAS": "1.0",
    "RERANK_POOL_MULTIPLIER": "3",
    "VECTOR_FETCH_PER_QUERY": "8",
    "RETRIEVAL_ENABLE_RESCUE": "false",
}

TUNING_BALANCED: dict[str, str] = {
    "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.45",
    "CROSS_ENCODER_LOGIT_BIAS": "0.25",
    "RERANK_POOL_MULTIPLIER": "4",
    "VECTOR_FETCH_PER_QUERY": "10",
    "RETRIEVAL_ENABLE_RESCUE": "false",
}

TUNING_PERMISSIVE: dict[str, str] = {
    "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.45",
    "CROSS_ENCODER_LOGIT_BIAS": "0.25",
    "RERANK_POOL_MULTIPLIER": "5",
    "VECTOR_FETCH_PER_QUERY": "12",
    "RETRIEVAL_ENABLE_RESCUE": "true",
}


def infer_preset_label(embedding_model: str, query_variant_mode: str) -> str:
    """Human-readable preset name from config values."""
    model = (embedding_model or "").lower()
    if "bge-base" in model:
        return "Higher-accuracy"
    if "bge-small" in model:
        return "Recommended"
    if (query_variant_mode or "").strip().lower() == "full":
        return "Higher-accuracy"
    return "Recommended"
