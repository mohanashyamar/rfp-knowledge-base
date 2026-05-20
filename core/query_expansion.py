"""
Local-only query expansion for hybrid search and reranking.

No network, no LLM, no cloud imports. Synonym map + length-aware focus phrases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from core import config

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "as", "is", "are", "was", "were", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "will", "would", "could", "should", "may", "might", "must",
    "can", "this", "that", "these", "those", "it", "its", "we", "you", "your", "our", "they",
    "their", "what", "which", "who", "whom", "how", "when", "where", "why", "all", "any",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only", "own",
    "same", "so", "than", "too", "very", "just", "also", "about", "into", "through", "during",
    "before", "after", "above", "below", "between", "under", "again", "further", "then", "once",
    "please", "describe", "provide", "explain", "list", "detail", "details",
})

# Trigger keyword (lowercase) -> extra standalone search phrases (not templates wrapping the query).
_RFP_SYNONYM_VARIANTS: dict[str, tuple[str, ...]] = {
    "certification": (
        "ISO 27001 SOC 2 security compliance certifications",
        "industry compliance certifications standards",
    ),
    "certifications": (
        "ISO 27001 SOC 2 security compliance certifications",
        "industry compliance certifications standards",
    ),
    "compliance": (
        "security risk compliance regulatory requirements",
        "ISO SOC GDPR PCI HIPAA compliance standards",
    ),
    "security": (
        "information security risk compliance controls",
        "security certifications audits penetration testing",
    ),
    "soc": ("SOC 2 Type II audit compliance report",),
    "iso": ("ISO 27001 information security management certification",),
    "gdpr": ("GDPR data protection privacy compliance",),
    "hipaa": ("HIPAA healthcare data compliance",),
    "pci": ("PCI DSS payment card compliance",),
    "audit": ("security audit compliance assessment",),
    "penetration": ("penetration testing security assessment",),
    "disaster": ("disaster recovery business continuity",),
    "recovery": ("disaster recovery backup business continuity",),
    "sla": ("service level agreement uptime support",),
    "offshore": ("offshore delivery model governance security",),
    "remote": ("remote work security VPN access controls",),
}


@dataclass(frozen=True)
class QueryExpansionResult:
    original: str
    rerank_query: str
    search_variants: list[str]


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split()).strip()


def _word_count(text: str) -> int:
    return len(_normalize_whitespace(text).split())


def _dedupe_variants(variants: list[str], max_count: int) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for variant in variants:
        key = variant.casefold()
        if not variant or key in seen:
            continue
        seen.add(key)
        out.append(variant)
        if len(out) >= max_count:
            break
    return out


def _synonym_variants(query_lower: str) -> list[str]:
    found: list[str] = []
    for trigger, phrases in _RFP_SYNONYM_VARIANTS.items():
        if trigger in query_lower:
            found.extend(phrases)
    return found


def _content_tokens(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in _STOPWORDS and len(t) > 1]


def _truncate_chars(text: str, max_chars: int) -> str:
    normalized = _normalize_whitespace(text)
    if len(normalized) <= max_chars:
        return normalized
    cut = normalized[:max_chars].rsplit(" ", 1)[0]
    return cut.strip() or normalized[:max_chars].strip()


def _focus_phrases(query: str, max_phrases: int = 4, max_chars: int = 128) -> list[str]:
    normalized = _normalize_whitespace(query)
    phrases: list[str] = []
    sentences = re.split(r"[.!?;\n]+", normalized)
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        phrases.append(_truncate_chars(sentence, max_chars))
    tokens = _content_tokens(normalized)
    if len(tokens) >= 3:
        window = min(8, len(tokens))
        phrases.append(_truncate_chars(" ".join(tokens[:window]), max_chars))
        if len(tokens) > window:
            phrases.append(_truncate_chars(" ".join(tokens[-window:]), max_chars))
    mid = len(tokens) // 2
    if len(tokens) >= 6:
        phrases.append(_truncate_chars(" ".join(tokens[mid - 2 : mid + 4]), max_chars))
    return _dedupe_variants([p for p in phrases if p], max_phrases)


def expand_query(query: str) -> QueryExpansionResult:
    """Expand a user query into local search variants and a rerank-focused string."""
    original = _normalize_whitespace(query)
    if not original:
        return QueryExpansionResult(original="", rerank_query="", search_variants=[])

    max_variants = config.QUERY_VARIANT_MAX
    long_threshold = config.QUERY_LONG_WORD_THRESHOLD
    query_lower = original.lower()
    variants: list[str] = [original]

    if _word_count(original) < long_threshold:
        variants.extend(_synonym_variants(query_lower))
    else:
        variants.extend(_focus_phrases(original, max_phrases=4))
        variants.extend(_synonym_variants(query_lower))

    search_variants = _dedupe_variants(variants, max_variants)
    if not search_variants:
        search_variants = [original]

    if _word_count(original) >= long_threshold:
        focus = _focus_phrases(original, max_phrases=1, max_chars=256)
        rerank_query = focus[0] if focus else _truncate_chars(original, 512)
    else:
        rerank_query = original

    return QueryExpansionResult(
        original=original,
        rerank_query=rerank_query,
        search_variants=search_variants,
    )


def legacy_full_variants(query: str) -> list[str]:
    """Deprecated template variants kept for QUERY_VARIANT_MODE=full."""
    return [
        query,
        f"company policy on {query}",
        f"previous RFP answer about {query}",
        f"compliance certification requirement {query}",
        f"technical specification {query}",
    ]
