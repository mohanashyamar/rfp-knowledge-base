"""
First-time local model download and .env bootstrap for offline embedding/reranking.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODEL_WEIGHT_FILE = "model.safetensors"
MODEL_CONFIG_FILE = "config.json"


@dataclass(frozen=True)
class LocalModelSpec:
    """Hugging Face repo id and project-relative folder under models/."""

    repo_id: str
    local_dir_name: str


DEFAULT_LOCAL_MODELS: tuple[LocalModelSpec, ...] = (
    LocalModelSpec("BAAI/bge-base-en-v1.5", "bge-base-en-v1.5"),
    LocalModelSpec("BAAI/bge-reranker-base", "bge-reranker-base"),
)


def resolve_model_path(project_root: Path, raw: str) -> str:
    """Return absolute path for models/... paths; leave Hugging Face repo ids unchanged."""
    text = (raw or "").strip().strip("'\"")
    if not text:
        return text
    path = Path(text)
    if path.is_absolute():
        return str(path.resolve())
    normalized = text.replace("\\", "/")
    if normalized.startswith("models/"):
        return str((project_root / path).resolve())
    return text


def model_dir(project_root: Path, local_dir_name: str) -> Path:
    return (project_root / "models" / local_dir_name).resolve()


def is_model_present(model_path: Path) -> bool:
    return (
        (model_path / MODEL_WEIGHT_FILE).is_file()
        and (model_path / MODEL_CONFIG_FILE).is_file()
    )


def _download_one(spec: LocalModelSpec, project_root: Path, console: Any) -> None:
    target = model_dir(project_root, spec.local_dir_name)
    if is_model_present(target):
        console.print(f"[green]OK[/green] {spec.local_dir_name} already present — skip download")
        return
    target.mkdir(parents=True, exist_ok=True)
    console.print(
        f"[blue]>[/blue] Downloading [bold]{spec.repo_id}[/bold] → models/{spec.local_dir_name} "
        "(requires internet)…"
    )
    prev_hub = os.environ.pop("HF_HUB_OFFLINE", None)
    prev_tf = os.environ.pop("TRANSFORMERS_OFFLINE", None)
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(
            repo_id=spec.repo_id,
            local_dir=str(target),
            local_dir_use_symlinks=False,
        )
    finally:
        if prev_hub is not None:
            os.environ["HF_HUB_OFFLINE"] = prev_hub
        if prev_tf is not None:
            os.environ["TRANSFORMERS_OFFLINE"] = prev_tf
    if not is_model_present(target):
        raise RuntimeError(
            f"Download finished but {MODEL_WEIGHT_FILE} missing in {target}"
        )
    console.print(f"[green]OK[/green] {spec.local_dir_name} ready")


def ensure_local_models(project_root: Path, console: Any) -> None:
    """Download default embedding + reranker weights into models/ if missing."""
    project_root = project_root.resolve()
    (project_root / "models").mkdir(parents=True, exist_ok=True)
    for spec in DEFAULT_LOCAL_MODELS:
        _download_one(spec, project_root, console)


def _read_env_lines(env_path: Path) -> list[str]:
    if not env_path.is_file():
        return []
    return env_path.read_text(encoding="utf-8").splitlines()


def _set_env_key(lines: list[str], key: str, value: str) -> list[str]:
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    out: list[str] = []
    replaced = False
    for line in lines:
        if pattern.match(line):
            out.append(f"{key}={value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key}={value}")
    return out


def bootstrap_env_file(project_root: Path, console: Any) -> Path:
    """
    Ensure .env exists; set relative model paths and HF_OFFLINE after download.
    """
    project_root = project_root.resolve()
    env_path = project_root / ".env"
    example_path = project_root / ".env.example"
    if not env_path.is_file() and example_path.is_file():
        shutil.copy2(example_path, env_path)
        console.print("[green]OK[/green] Created .env from .env.example")
    lines = _read_env_lines(env_path)
    embed_rel = "models/bge-base-en-v1.5"
    rerank_rel = "models/bge-reranker-base"
    lines = _set_env_key(lines, "EMBEDDING_MODEL", embed_rel)
    lines = _set_env_key(lines, "RERANKER_MODEL", rerank_rel)
    lines = _set_env_key(lines, "HF_OFFLINE", "true")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    console.print(f"[green]OK[/green] .env model paths → {embed_rel}, {rerank_rel}")
    return env_path
