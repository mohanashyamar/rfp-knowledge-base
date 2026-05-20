"""
Hugging Face offline / air-gapped loading helpers.

When HF_OFFLINE=true, sets standard Hub env vars and passes local_files_only
to model constructors so loads use cache or local paths only.
"""

from __future__ import annotations

import os
from pathlib import Path

_CONFIGURED = False


def is_hf_offline() -> bool:
    from core import config
    return bool(getattr(config, "HF_OFFLINE", False))


def configure_hf_offline() -> None:
    """Apply HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE when HF_OFFLINE is enabled."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True
    if not is_hf_offline():
        return
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"


def hf_model_kwargs() -> dict[str, bool]:
    if is_hf_offline():
        return {"local_files_only": True}
    return {}


def hf_cache_hint() -> str:
    custom = os.getenv("HF_HOME", "").strip()
    if custom:
        return custom
    return str(Path.home() / ".cache" / "huggingface")


def offline_load_error_hint(model_id: str) -> str:
    return (
        f"HF_OFFLINE is enabled but '{model_id}' is not available locally. "
        f"Prefetch while online (huggingface-cli download {model_id}) or set a local folder path "
        f"in EMBEDDING_MODEL / RERANKER_MODEL. Cache: {hf_cache_hint()}"
    )
