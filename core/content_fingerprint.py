"""Stable content fingerprints for ingest deduplication (not password storage)."""

from __future__ import annotations

import hashlib

_FINGERPRINT_HEX_LENGTH = 12


def content_fingerprint(data: bytes) -> str:
    """Return a short SHA-256 digest used only to detect unchanged uploaded files."""
    return hashlib.sha256(data).hexdigest()[:_FINGERPRINT_HEX_LENGTH]
