"""BM25 sparse-index tokenization helpers."""

from __future__ import annotations

import re

_COMPOUND_SEPARATORS = "-_/"


def _is_bm25_token_char(char: str) -> bool:
    return char.isalnum() or char in _COMPOUND_SEPARATORS


def _is_valid_compound_run(run: str) -> bool:
    if not any(separator in run for separator in _COMPOUND_SEPARATORS):
        return False
    pieces = [piece for piece in re.split(r"[-_/]", run) if piece]
    return bool(pieces) and all(piece.isalnum() for piece in pieces)


def _compound_tokens_for_bm25(lowered: str) -> list[str]:
    """Extract hyphen/underscore/slash compounds without ReDoS-prone regex."""
    compounds: list[str] = []
    index = 0
    length = len(lowered)
    while index < length:
        if not _is_bm25_token_char(lowered[index]):
            index += 1
            continue
        start = index
        while index < length and _is_bm25_token_char(lowered[index]):
            index += 1
        run = lowered[start:index]
        if _is_valid_compound_run(run):
            compounds.append(run)
    return compounds


def tokenize_for_bm25(text: str) -> list[str]:
    """
    Tokenize text for the BM25 sparse index.

    Splits on whitespace and punctuation while also preserving
    hyphenated/underscored/slashed compounds as additional tokens.
    """
    lowered = text.lower()
    parts = re.findall(r"[a-z0-9]+", lowered)
    compounds = _compound_tokens_for_bm25(lowered)
    return parts + compounds
