"""Query variant expansion helpers (keeps vectorstore.search_with_diagnostics simpler)."""

from __future__ import annotations

from core import config
from core.query_expansion import QueryExpansionResult, expand_query, legacy_full_variants


def dedupe_variants(variants: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for variant in variants:
        key = variant.casefold()
        if variant and key not in seen:
            seen.add(key)
            out.append(variant)
    return out


def minimal_query_expansion(query: str, extra: list[str] | None) -> QueryExpansionResult:
    original = " ".join(query.split()).strip()
    variants = [original] if original else []
    if extra:
        variants.extend(extra)
    search_variants = dedupe_variants(variants) or ([original] if original else [])
    return QueryExpansionResult(
        original=original,
        rerank_query=original,
        search_variants=search_variants,
    )


def full_query_expansion(query: str, extra: list[str] | None) -> QueryExpansionResult:
    variants = legacy_full_variants(query)
    if extra:
        variants.extend(extra)
    original = " ".join(query.split()).strip()
    search_variants = dedupe_variants(variants) or ([original] if original else [])
    return QueryExpansionResult(
        original=original,
        rerank_query=original,
        search_variants=search_variants,
    )


def smart_query_expansion(query: str, extra: list[str] | None) -> QueryExpansionResult:
    expansion = expand_query(query)
    if not extra:
        return expansion
    merged = dedupe_variants(list(expansion.search_variants) + list(extra))
    return QueryExpansionResult(
        original=expansion.original,
        rerank_query=expansion.rerank_query,
        search_variants=merged[: config.QUERY_VARIANT_MAX],
    )


def expand_query_for_search(
    query: str,
    extra: list[str] | None = None,
    mode: str | None = None,
) -> QueryExpansionResult:
    variant_mode = (mode or config.QUERY_VARIANT_MODE).strip().lower()
    if variant_mode == "minimal":
        return minimal_query_expansion(query, extra)
    if variant_mode == "full":
        return full_query_expansion(query, extra)
    return smart_query_expansion(query, extra)


def make_query_variants(
    query: str,
    extra: list[str] | None = None,
    mode: str | None = None,
) -> list[str]:
    return expand_query_for_search(query, extra, mode).search_variants
