"""
core/retrieval.py
-----------------
Shared adaptive retrieval orchestration for API and MCP callers.
"""

from __future__ import annotations

from dataclasses import dataclass
import time

from core import config, reranker, vectorstore
from core.logger import log


@dataclass
class RetrievalMetadata:
    variant_count: int
    variant_failures: int
    candidate_count: int
    rerank_count: int
    source_count: int
    retrieval_ms: float
    rerank_ms: float
    total_ms: float
    top_score: float
    used_rescue: bool


@dataclass
class RetrievalOutcome:
    status: str
    message: str
    results: list
    metadata: RetrievalMetadata


def _log_no_match_forensics(
    *,
    query: str,
    message: str,
    ranked: list,
    diagnostics: vectorstore.SearchDiagnostics,
    threshold: float,
) -> None:
    if not config.RETRIEVAL_LOG_NO_MATCH_CANDIDATES:
        return
    top_k = config.RETRIEVAL_LOG_NO_MATCH_TOP_K
    snippet_max = config.RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS
    log.info(
        "RETRIEVAL no_match forensics | query=%r | threshold=%.3f | variant_count=%s | "
        "variant_failures=%s | candidate_count=%s | reranked=%s | message=%r",
        query,
        threshold,
        diagnostics.variant_count,
        diagnostics.variant_failures,
        diagnostics.candidate_count,
        len(ranked),
        message,
    )
    for idx, hit in enumerate(ranked[:top_k]):
        doc = hit.document or ""
        snippet = " ".join(doc.split())
        if len(snippet) > snippet_max:
            snippet = snippet[: snippet_max - 1] + "…"
        raw_logit = getattr(hit, "raw_rerank_logit", 0.0)
        log.info(
            "  no_match candidate[%s] rerank=%.3f raw_logit=%.3f vector=%.3f source=%r page=%s chunk_id=%r | %s",
            idx,
            hit.rerank_score,
            raw_logit,
            hit.vector_score,
            hit.source,
            hit.page,
            hit.chunk_id,
            snippet,
        )


def _passes_confidence_gate(ranked: list, threshold: float) -> bool:
    """Accept when top score clears threshold or leads #2 by margin (clustered scores)."""
    if not ranked:
        return False
    top_score = ranked[0].rerank_score
    if top_score >= threshold:
        return True
    margin = float(getattr(config, "RETRIEVAL_CONFIDENCE_MARGIN", 0.05))
    if len(ranked) >= 2 and (top_score - ranked[1].rerank_score) >= margin:
        return True
    return False


def _classify_retrieval_status(
    ranked: list,
    diagnostics,
    threshold: float,
) -> tuple[str, str, float]:
    top_score = ranked[0].rerank_score if ranked else 0.0
    if diagnostics.variant_failures >= diagnostics.variant_count and diagnostics.variant_count > 0:
        return "retrieval_error", "All query variants failed during retrieval.", top_score
    if not ranked:
        return "no_match", "No relevant content found in knowledge base.", top_score
    if not _passes_confidence_gate(ranked, threshold):
        return (
            "no_match",
            f"Top relevance score below threshold ({top_score:.3f} < {threshold:.3f}).",
            top_score,
        )
    return "ok", "Retrieved relevant content.", top_score


def execute_retrieval(
    *,
    query: str,
    max_results: int,
    where: dict | None = None,
    query_variants: list[str] | None = None,
) -> RetrievalOutcome:
    total_start = time.perf_counter()
    threshold = config.RETRIEVAL_CONFIDENCE_THRESHOLD
    used_rescue = False

    if not vectorstore.is_ready():
        metadata = RetrievalMetadata(0, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, False)
        return RetrievalOutcome(
            status="kb_not_ready",
            message="Knowledge base is not ready.",
            results=[],
            metadata=metadata,
        )

    chunk_count = vectorstore.status().chunk_count
    if chunk_count == 0:
        metadata = RetrievalMetadata(0, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, False)
        return RetrievalOutcome(
            status="empty_kb",
            message="Knowledge base is ready but empty.",
            results=[],
            metadata=metadata,
        )

    expansion = vectorstore.expand_query_for_search(
        query,
        query_variants or None,
        mode=config.QUERY_VARIANT_MODE,
    )
    queries = expansion.search_variants
    retrieval_start = time.perf_counter()
    raw_results, diagnostics = vectorstore.search_with_diagnostics(
        queries,
        top_n=max_results,
        where=where,
    )
    retrieval_ms = (time.perf_counter() - retrieval_start) * 1000

    rerank_start = time.perf_counter()
    ranked = reranker.rerank(
        query,
        raw_results,
        top_n=max_results,
        instruction=config.RERANK_INSTRUCTION,
        rerank_query=expansion.rerank_query,
    )
    rerank_ms = (time.perf_counter() - rerank_start) * 1000

    status, message, top_score = _classify_retrieval_status(ranked, diagnostics, threshold)

    if status != "ok" and config.RETRIEVAL_ENABLE_RESCUE:
        rescue_mode = config.RETRIEVAL_RESCUE_VARIANT_MODE
        rescue_top_n = max_results * config.RETRIEVAL_RESCUE_TOPN_MULTIPLIER
        rescue_expansion = vectorstore.expand_query_for_search(
            query,
            query_variants or None,
            mode=rescue_mode,
        )
        rescue_queries = rescue_expansion.search_variants
        used_rescue = True

        retrieval_start = time.perf_counter()
        rescue_raw, rescue_diagnostics = vectorstore.search_with_diagnostics(
            rescue_queries,
            top_n=rescue_top_n,
            where=where,
        )
        retrieval_ms += (time.perf_counter() - retrieval_start) * 1000

        rerank_start = time.perf_counter()
        rescue_ranked = reranker.rerank(
            query,
            rescue_raw,
            top_n=max_results,
            instruction=config.RERANK_INSTRUCTION,
            rerank_query=rescue_expansion.rerank_query,
        )
        rerank_ms += (time.perf_counter() - rerank_start) * 1000

        diagnostics = rescue_diagnostics
        ranked = rescue_ranked
        top_score = ranked[0].rerank_score if ranked else 0.0

        status, message, top_score = _classify_retrieval_status(ranked, diagnostics, threshold)
        if status == "ok":
            message = "Retrieved relevant content using rescue retrieval."
        elif status == "retrieval_error":
            message = "Retrieval failed in both fast and rescue paths."
        elif status == "no_match" and ranked:
            message = f"Rescue retrieval still below confidence threshold ({top_score:.3f})."
        elif status == "no_match":
            message = "No relevant content found after rescue retrieval."

    if status == "no_match":
        _log_no_match_forensics(
            query=query,
            message=message,
            ranked=ranked,
            diagnostics=diagnostics,
            threshold=threshold,
        )
    total_ms = (time.perf_counter() - total_start) * 1000
    metadata = RetrievalMetadata(
        variant_count=diagnostics.variant_count,
        variant_failures=diagnostics.variant_failures,
        candidate_count=diagnostics.candidate_count,
        rerank_count=len(ranked),
        source_count=len({result.source for result in ranked}),
        retrieval_ms=round(retrieval_ms, 2),
        rerank_ms=round(rerank_ms, 2),
        total_ms=round(total_ms, 2),
        top_score=round(top_score, 4),
        used_rescue=used_rescue,
    )
    return RetrievalOutcome(status=status, message=message, results=ranked, metadata=metadata)
