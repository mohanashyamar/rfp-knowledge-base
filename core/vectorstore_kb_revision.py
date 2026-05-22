"""Knowledge-base disk revision marker (cross-process Chroma/BM25 sync)."""

from __future__ import annotations

import time

from core import config

KB_REVISION_MARKER = ".kb_epoch"
_last_synced_kb_revision: str = ""


def read_kb_revision_marker() -> str:
    path = config.active_vector_db_path() / KB_REVISION_MARKER
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def bump_kb_revision_marker() -> None:
    """Notify all processes that the on-disk KB changed (must call after Chroma/BM25 writes)."""
    path = config.active_vector_db_path() / KB_REVISION_MARKER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(time.time_ns()), encoding="utf-8")


def mark_kb_revision_synced() -> None:
    global _last_synced_kb_revision
    _last_synced_kb_revision = read_kb_revision_marker()


def last_synced_kb_revision() -> str:
    return _last_synced_kb_revision


def set_last_synced_kb_revision(value: str) -> None:
    global _last_synced_kb_revision
    _last_synced_kb_revision = value
