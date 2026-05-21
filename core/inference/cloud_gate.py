"""
Unified gate for cloud retrieval providers (TIR, Gemini embed/rerank, Jina).

Hard separation: local and cloud stacks do not fall back to each other.
`CLOUD_INFERENCE_ENABLED` is the single master switch.
"""

from __future__ import annotations

from urllib.parse import urlparse

from core import config

LOCAL_LLM_PROVIDERS: frozenset[str] = frozenset({"", "ollama"})
CLOUD_LLM_PROVIDERS: frozenset[str] = frozenset({"openai", "anthropic", "groq", "gemini"})


class InferenceStackError(RuntimeError):
    """Raised when an operation violates the active local/cloud inference stack."""


def is_cloud_inference_enabled() -> bool:
    """True when cloud retrieval paths may run."""
    return bool(getattr(config, "CLOUD_INFERENCE_ENABLED", False))


def _parse_bool(value: str | None) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes")


def _normalize_provider(value: str | None) -> str:
    return str(value or "").strip().lower()


def _is_local_llm_base_url(base_url: str) -> bool:
    raw = str(base_url or "").strip()
    if not raw:
        return False
    try:
        host = (urlparse(raw).hostname or "").lower()
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local")


def assert_llm_provider_allowed(
    provider: str | None,
    base_url: str | None = None,
    *,
    cloud_enabled: bool | None = None,
) -> None:
    """
    Enforce LLM provider matches the active stack.

    Local stack: empty (disabled) or ollama; optional private base URL only when cloud is off.
    Cloud stack: openai | anthropic | groq | gemini, or empty (retrieval-only).

    Pass ``cloud_enabled`` when validating a merged config dict before it is loaded into
    ``config`` (e.g. Settings PUT). When omitted, uses runtime ``CLOUD_INFERENCE_ENABLED``.
    """
    normalized = _normalize_provider(provider)
    if not normalized:
        return
    cloud_on = is_cloud_inference_enabled() if cloud_enabled is None else cloud_enabled
    if cloud_on:
        if normalized in LOCAL_LLM_PROVIDERS and normalized:
            raise InferenceStackError(
                "Ollama is not allowed when cloud inference is enabled. "
                "Use a cloud LLM provider or leave LLM_PROVIDER empty."
            )
        if normalized not in CLOUD_LLM_PROVIDERS:
            raise InferenceStackError(
                f"LLM provider '{normalized}' is not allowed in cloud mode. "
                f"Use one of: {', '.join(sorted(CLOUD_LLM_PROVIDERS))}."
            )
        return
    if normalized in CLOUD_LLM_PROVIDERS:
        raise InferenceStackError(
            f"Cloud LLM provider '{normalized}' is not allowed when cloud inference is disabled. "
            "Use ollama or leave LLM_PROVIDER empty for search-only mode."
        )
    if normalized != "ollama":
        if _is_local_llm_base_url(base_url or ""):
            return
        raise InferenceStackError(
            f"LLM provider '{normalized}' is not allowed in local mode. "
            "Use ollama, leave LLM_PROVIDER empty, or set LLM_BASE_URL to a private host."
        )


def assert_cloud_retrieval_configured() -> None:
    """Require a configured cloud embed + rerank path when cloud inference is on."""
    if not is_cloud_inference_enabled():
        return
    embed_ok = (
        (config.TIR_ENABLED and config.TIR_EMBED_URL and config.TIR_API_KEY)
        or (
            _normalize_provider(config.EMBEDDING_PROVIDER) == "gemini"
            and config.GEMINI_API_KEY
        )
    )
    if not embed_ok:
        raise InferenceStackError(
            "Cloud inference is enabled but no embedding provider is configured. "
            "Enable TIR (URL + API key) or set EMBEDDING_PROVIDER=gemini with GEMINI_API_KEY."
        )
    rerank_provider = _normalize_provider(config.RERANK_PROVIDER)
    rerank_ok = (
        rerank_provider in ("gemini", "jina")
        or (config.TIR_ENABLED and config.TIR_RERANKER_URL and config.TIR_API_KEY)
    )
    if not rerank_ok:
        raise InferenceStackError(
            "Cloud inference is enabled but no rerank provider is configured. "
            "Set RERANK_PROVIDER to gemini or jina (with API keys), or enable TIR rerank."
        )


def _validate_local_config_stack(merged: dict[str, str]) -> None:
    if _normalize_provider(merged.get("EMBEDDING_PROVIDER")) not in ("", "local"):
        raise InferenceStackError(
            "EMBEDDING_PROVIDER must be 'local' when cloud inference is disabled."
        )
    if _normalize_provider(merged.get("RERANK_PROVIDER")) not in ("", "local"):
        raise InferenceStackError(
            "RERANK_PROVIDER must be 'local' when cloud inference is disabled."
        )
    if _parse_bool(merged.get("TIR_ENABLED")):
        raise InferenceStackError(
            "TIR_ENABLED must be false when cloud inference is disabled."
        )


def _validate_cloud_config_stack(merged: dict[str, str]) -> None:
    embed_provider = _normalize_provider(merged.get("EMBEDDING_PROVIDER"))
    if embed_provider == "local":
        tir_ready = (
            _parse_bool(merged.get("TIR_ENABLED"))
            and str(merged.get("TIR_EMBED_URL", "")).strip()
            and str(merged.get("TIR_API_KEY", "")).strip()
        )
        if not tir_ready:
            raise InferenceStackError(
                "Cloud mode requires TIR embedding or EMBEDDING_PROVIDER=gemini."
            )
    rerank_provider = _normalize_provider(merged.get("RERANK_PROVIDER"))
    if rerank_provider == "local":
        tir_rerank_ready = (
            _parse_bool(merged.get("TIR_ENABLED"))
            and str(merged.get("TIR_RERANKER_URL", "")).strip()
            and str(merged.get("TIR_API_KEY", "")).strip()
        )
        if not tir_rerank_ready:
            raise InferenceStackError(
                "Cloud mode requires TIR, gemini, or jina reranking — not local."
            )


def validate_config_stack(merged: dict[str, str]) -> None:
    """Validate a full or partial config dict against hard stack rules."""
    cloud_on = _parse_bool(merged.get("CLOUD_INFERENCE_ENABLED"))
    llm_provider = _normalize_provider(merged.get("LLM_PROVIDER"))
    llm_base = str(merged.get("LLM_BASE_URL", "") or "").strip()
    if llm_provider:
        assert_llm_provider_allowed(llm_provider, llm_base, cloud_enabled=cloud_on)
    if not cloud_on:
        _validate_local_config_stack(merged)
        return
    _validate_cloud_config_stack(merged)


def normalize_local_only_env(updates: dict[str, str]) -> dict[str, str]:
    """
    When the client explicitly disables cloud inference, clear related cloud keys.
    Partial saves that omit CLOUD_INFERENCE_ENABLED are left unchanged.
    """
    if "CLOUD_INFERENCE_ENABLED" not in updates:
        return dict(updates)
    out = dict(updates)
    if _parse_bool(out.get("CLOUD_INFERENCE_ENABLED")):
        return out
    out["TIR_ENABLED"] = "false"
    out["GEMINI_ENABLE_DEMO"] = "false"
    out["EMBEDDING_PROVIDER"] = "local"
    out["RERANK_PROVIDER"] = "local"
    llm_provider = _normalize_provider(out.get("LLM_PROVIDER"))
    if llm_provider in CLOUD_LLM_PROVIDERS:
        out["LLM_PROVIDER"] = ""
        out["LLM_API_KEY"] = ""
        out["LLM_MODEL"] = ""
    return out


def normalize_cloud_only_env(updates: dict[str, str]) -> dict[str, str]:
    """
    When the client explicitly enables cloud inference, clear local-only LLM choice.
    Partial saves that omit CLOUD_INFERENCE_ENABLED are left unchanged.
    """
    if "CLOUD_INFERENCE_ENABLED" not in updates:
        return dict(updates)
    out = dict(updates)
    if not _parse_bool(out.get("CLOUD_INFERENCE_ENABLED")):
        return out
    llm_provider = _normalize_provider(out.get("LLM_PROVIDER"))
    if llm_provider == "ollama":
        out["LLM_PROVIDER"] = ""
        out["LLM_API_KEY"] = ""
        out["LLM_MODEL"] = ""
        out["LLM_BASE_URL"] = ""
    return out


def cloud_provider_error(operation: str, cause: Exception | str) -> InferenceStackError:
    """Build a consistent error when a cloud provider fails (no local fallback)."""
    detail = str(cause)
    return InferenceStackError(
        f"{operation} failed in cloud mode (no local fallback): {detail}"
    )
