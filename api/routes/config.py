"""
api/routes/config.py
--------------------
Configuration management — read and write the project's .env file via REST.
Used by the UI configuration panel to persist settings without editing files.

GET merges disk `.env` with built-in defaults for each allowed key (unknown `.env`
keys are ignored in the JSON response so manual extras do not break PUT validation).

Keep `_BUILTIN_DEFAULTS` in sync with `os.getenv(..., default)` literals in
[`core/config.py`](core/config.py).
"""

import os
import threading
import time
import importlib
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from dotenv import dotenv_values, set_key
from core.logger import log
from core import config as core_config
from core import vectorstore, reranker
from core.inference.cloud_gate import (
    InferenceStackError,
    normalize_cloud_only_env,
    normalize_local_only_env,
    validate_config_stack,
)

router = APIRouter(prefix="/api/config", tags=["config"])

_ENV_PATH = Path(__file__).parent.parent.parent / ".env"

# Keys that require an API restart to take effect (models are loaded once at startup).
_RESTART_REQUIRED_KEYS = {
    "CLOUD_INFERENCE_ENABLED",
    "TIR_ENABLED", "TIR_API_KEY", "TIR_EMBED_URL", "TIR_RERANKER_URL",
    "GEMINI_ENABLE_DEMO", "GEMINI_API_KEY", "GEMINI_EMBEDDING_MODEL", "GEMINI_RERANK_MODEL", "GEMINI_CHAT_MODEL",
    "JINA_API_KEY", "JINA_RERANK_MODEL",
    "EMBEDDING_PROVIDER", "RERANK_PROVIDER",
    "EMBEDDING_MODEL", "RERANKER_MODEL",
    "LOCAL_EMBEDDING_FAMILY", "LOCAL_RERANKER_BACKEND",
    "RERANKER_LOAD_IN_4BIT", "RERANKER_LOAD_IN_8BIT",
    "RERANKER_QUANT_TYPE", "RERANKER_DEVICE_MAP",
    "COLLECTION_NAME",
}

# Only keys the UI is allowed to touch — prevents arbitrary env injection.
_ALLOWED_KEYS = {
    # Cloud retrieval gate
    "CLOUD_INFERENCE_ENABLED",
    "RETRIEVAL_PRESET",
    # TIR Cloud
    "TIR_ENABLED", "TIR_API_KEY", "TIR_EMBED_URL", "TIR_RERANKER_URL",
    # Gemini demo
    "GEMINI_ENABLE_DEMO", "GEMINI_API_KEY", "GEMINI_EMBEDDING_MODEL", "GEMINI_RERANK_MODEL", "GEMINI_CHAT_MODEL",
    "JINA_API_KEY", "JINA_RERANK_MODEL",
    "EMBEDDING_PROVIDER", "RERANK_PROVIDER",
    # Local models
    "EMBEDDING_MODEL", "RERANKER_MODEL",
    "LOCAL_EMBEDDING_FAMILY", "LOCAL_RERANKER_BACKEND",
    "RERANKER_LOAD_IN_4BIT", "RERANKER_LOAD_IN_8BIT",
    "RERANKER_QUANT_TYPE", "RERANKER_DEVICE_MAP",
    # LLM generation
    "LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_MAX_OUTPUT_TOKENS",
    # Chunking
    "INGEST_CHUNK_SIZE_TOKENS", "INGEST_CHUNK_OVERLAP_TOKENS", "INGEST_MIN_CHUNK_CHARS",
    # Retrieval tuning
    "VECTOR_FETCH_PER_QUERY", "RERANK_POOL_MULTIPLIER",
    "RRF_K", "RRF_WEIGHT_DENSE", "RRF_WEIGHT_SPARSE",
    "QUERY_VARIANT_MODE",
    "QUERY_LONG_WORD_THRESHOLD",
    "QUERY_VARIANT_MAX",
    "RETRIEVAL_ENABLE_RESCUE", "RETRIEVAL_CONFIDENCE_THRESHOLD",
    "RETRIEVAL_CONFIDENCE_MARGIN",
    "RETRIEVAL_RESCUE_TOPN_MULTIPLIER", "RETRIEVAL_RESCUE_VARIANT_MODE",
    "RETRIEVAL_LOG_NO_MATCH_CANDIDATES", "RETRIEVAL_LOG_NO_MATCH_TOP_K",
    "RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS",
    "CROSS_ENCODER_LOGIT_BIAS", "RERANK_INSTRUCTION",
    # Throughput
    "RERANKER_MICRO_BATCH_SIZE", "RERANKER_MAX_CONCURRENT",
    "INGEST_BATCH_SIZE", "INGEST_PARSE_WORKERS",
    # System
    "COLLECTION_NAME",
}

_LIVE_APPLY_SAFE_KEYS = _ALLOWED_KEYS - _RESTART_REQUIRED_KEYS

_INGEST_ONLY_KEYS = {
    "INGEST_CHUNK_SIZE_TOKENS",
    "INGEST_CHUNK_OVERLAP_TOKENS",
    "INGEST_MIN_CHUNK_CHARS",
}

# Must match core/config.py defaults for getenv(..., "literal").
_BUILTIN_DEFAULTS: dict[str, str] = {
    "CLOUD_INFERENCE_ENABLED": "false",
    "RETRIEVAL_PRESET": "recommended",
    "TIR_ENABLED": "false",
    "TIR_API_KEY": "",
    "TIR_EMBED_URL": "",
    "TIR_RERANKER_URL": "",
    "GEMINI_ENABLE_DEMO": "false",
    "GEMINI_API_KEY": "",
    "GEMINI_EMBEDDING_MODEL": "gemini-embedding-2",
    "GEMINI_RERANK_MODEL": "gemini-1.5-flash",
    "GEMINI_CHAT_MODEL": "gemini-1.5-flash",
    "JINA_API_KEY": "",
    "JINA_RERANK_MODEL": "jina-reranker-v2-base-multilingual",
    "EMBEDDING_PROVIDER": "local",
    "RERANK_PROVIDER": "local",
    "EMBEDDING_MODEL": "BAAI/bge-small-en-v1.5",
    "RERANKER_MODEL": "BAAI/bge-reranker-base",
    "LOCAL_EMBEDDING_FAMILY": "bge",
    "LOCAL_RERANKER_BACKEND": "cross_encoder",
    "RERANKER_LOAD_IN_4BIT": "false",
    "RERANKER_LOAD_IN_8BIT": "false",
    "RERANKER_QUANT_TYPE": "nf4",
    "RERANKER_DEVICE_MAP": "auto",
    "LLM_PROVIDER": "",
    "LLM_API_KEY": "",
    "LLM_MODEL": "",
    "LLM_BASE_URL": "",
    "LLM_MAX_OUTPUT_TOKENS": "8192",
    "INGEST_CHUNK_SIZE_TOKENS": "512",
    "INGEST_CHUNK_OVERLAP_TOKENS": "50",
    "INGEST_MIN_CHUNK_CHARS": "40",
    "VECTOR_FETCH_PER_QUERY": "10",
    "RERANK_POOL_MULTIPLIER": "4",
    "RRF_K": "60",
    "RRF_WEIGHT_DENSE": "1.0",
    "RRF_WEIGHT_SPARSE": "1.0",
    "QUERY_VARIANT_MODE": "smart",
    "QUERY_LONG_WORD_THRESHOLD": "12",
    "QUERY_VARIANT_MAX": "6",
    "RETRIEVAL_ENABLE_RESCUE": "false",
    "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.45",
    "RETRIEVAL_CONFIDENCE_MARGIN": "0.05",
    "RETRIEVAL_RESCUE_TOPN_MULTIPLIER": "2",
    "RETRIEVAL_RESCUE_VARIANT_MODE": "smart",
    "RETRIEVAL_LOG_NO_MATCH_CANDIDATES": "false",
    "RETRIEVAL_LOG_NO_MATCH_TOP_K": "5",
    "RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS": "200",
    "CROSS_ENCODER_LOGIT_BIAS": "0.25",
    "RERANK_INSTRUCTION": "Retrieve the most relevant passage for the given question.",
    "RERANKER_MICRO_BATCH_SIZE": "8",
    "RERANKER_MAX_CONCURRENT": "1",
    "INGEST_BATCH_SIZE": "32",
    "INGEST_PARSE_WORKERS": "2",
    "COLLECTION_NAME": "rfp_knowledge",
}


def _normalized_env_value(value: str | None) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _env_values_equal(left: str | None, right: str | None) -> bool:
    return _normalized_env_value(left) == _normalized_env_value(right)


def _effective_disk_value(key: str, raw_disk: dict[str, str]) -> str:
    if key in raw_disk and raw_disk[key] is not None and str(raw_disk[key]).strip() != "":
        return str(raw_disk[key]).strip()
    return _BUILTIN_DEFAULTS[key]


def _keys_with_value_changes(updates: dict[str, str], raw_disk: dict[str, str]) -> list[str]:
    changed: list[str] = []
    for key, new_value in updates.items():
        old_value = _effective_disk_value(key, raw_disk)
        if not _env_values_equal(old_value, new_value):
            changed.append(key)
    return sorted(changed)


def _reload_config_only() -> None:
    """Reload core.config in-process (hot retrieval tuning, no model reload)."""
    importlib.reload(core_config)


def _reload_models() -> None:
    """Reload embedding/reranker weights and Chroma collection binding."""
    vectorstore.load()
    reranker.preload()


def _reload_runtime_components() -> None:
    """Full reload: config module + models (used after manual restart path)."""
    _reload_config_only()
    _reload_models()


def _merged_config_from_disk() -> dict[str, str]:
    raw = dict(dotenv_values(_ENV_PATH)) if _ENV_PATH.exists() else {}
    out: dict[str, str] = {}
    for key in sorted(_ALLOWED_KEYS):
        if key in raw and raw[key] is not None and str(raw[key]).strip() != "":
            out[key] = str(raw[key]).strip()
        else:
            out[key] = _BUILTIN_DEFAULTS[key]
    return out


def _merged_after_updates(updates: dict[str, str]) -> dict[str, str]:
    base = _merged_config_from_disk()
    for key, value in updates.items():
        base[key] = value
    return base


@router.get("")
def get_config() -> dict[str, str]:
    """Return allowed keys only: `.env` values merged with built-in defaults when unset."""
    return _merged_config_from_disk()


class ConfigUpdate(BaseModel):
    updates: dict[str, str]


@router.put(
    "",
    responses={
        400: {
            "description": "Disallowed config keys or invalid inference stack configuration",
        },
    },
)
def update_config(body: ConfigUpdate):
    """
    Write changed values back to the `.env` file.
    Only keys present in `updates` are written (partial saves supported).
    """
    if not _ENV_PATH.exists():
        _ENV_PATH.touch()

    bad_keys = set(body.updates.keys()) - _ALLOWED_KEYS
    if bad_keys:
        raise HTTPException(status_code=400, detail=f"Disallowed config keys: {sorted(bad_keys)}")

    raw_disk = dict(dotenv_values(_ENV_PATH)) if _ENV_PATH.exists() else {}
    merged_updates = normalize_cloud_only_env(normalize_local_only_env(dict(body.updates)))
    try:
        validate_config_stack(_merged_after_updates(merged_updates))
    except InferenceStackError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    value_changed_keys = _keys_with_value_changes(merged_updates, raw_disk)

    for key in value_changed_keys:
        value = merged_updates[key]
        set_key(str(_ENV_PATH), key, value, quote_mode="auto")
        os.environ[key] = value

    _SENSITIVE = {"KEY", "TOKEN", "SECRET", "PASSWORD"}
    logged = {
        k: "***" if any(s in k.upper() for s in _SENSITIVE) else merged_updates[k]
        for k in value_changed_keys
    }
    if logged:
        log.info(f"CONFIG updated: {logged}")
    else:
        log.info("CONFIG save: no value changes detected")

    restart_required_keys = sorted(set(value_changed_keys) & _RESTART_REQUIRED_KEYS)
    live_apply_keys = sorted(set(value_changed_keys) & _LIVE_APPLY_SAFE_KEYS)
    reingest_recommended_keys = sorted(set(value_changed_keys) & _INGEST_ONLY_KEYS)
    restart_required = bool(restart_required_keys)
    applied_live = False
    if value_changed_keys:
        _reload_config_only()
        if live_apply_keys and not restart_required:
            applied_live = True
    return {
        "status": "saved",
        "changed_keys": value_changed_keys,
        "updated": value_changed_keys,
        "restart_required": restart_required,
        "restart_required_keys": restart_required_keys,
        "reingest_recommended": bool(reingest_recommended_keys),
        "reingest_recommended_keys": reingest_recommended_keys,
        "applied_live": applied_live,
        "applied_live_keys": live_apply_keys if applied_live else [],
    }


@router.post("/restart")
def restart_api():
    """
    Gracefully exit with sentinel code 3.
    app.py detects this exit code and relaunches the API process so the
    new .env values are picked up from disk.
    """
    log.info("API restart triggered via UI — exiting with restart sentinel")
    threading.Thread(target=lambda: (time.sleep(0.4), os._exit(3)), daemon=True).start()
    return {"status": "restarting"}


@router.post("/restart-all")
def restart_all_services():
    """
    Gracefully exit with sentinel code 4.
    app.py can detect this code and relaunch API + MCP (when managed by the same app.py session).
    """
    log.info("Full restart triggered via UI — exiting with restart-all sentinel")
    threading.Thread(target=lambda: (time.sleep(0.4), os._exit(4)), daemon=True).start()
    return {"status": "restarting_all"}
