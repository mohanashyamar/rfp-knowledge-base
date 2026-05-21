"""
api/routes/search.py
--------------------
POST /api/search — hybrid search + single-stage reranking

Returns ranked chunks from the knowledge base.
The caller (web UI, LLM agent, or any HTTP client) handles
answer synthesis with their own LLM of choice.
"""

from core.logger import log
from fastapi import APIRouter, HTTPException
from core import vectorstore
from core.retrieval import execute_retrieval
from api.http_responses import HTTP_503
from api.models import SearchRequest, SearchResponse, ChunkResult

# API Route
router = APIRouter(prefix="/api", tags=["search"])


@router.post(
    "/search",
    response_model=SearchResponse,
    summary="Search knowledge base",
    responses=HTTP_503,
)
async def search(req: SearchRequest):
    """
    Search the local RFP knowledge base using hybrid retrieval
    and reranking.

    **Pipeline:**
    1. Query variants (`QUERY_VARIANT_MODE`: minimal vs full templates)
    2. Dense Chroma search + sparse BM25 per variant; weighted RRF merge; dedupe; cap to `max_results × RERANK_POOL_MULTIPLIER`
    3. Rerank every candidate in that pool (`RERANK_PROVIDER` / local `CrossEncoder` or generative / TIR / Gemini / Jina)
    4. Return top `max_results` by `rerank_score` (subject to `RETRIEVAL_CONFIDENCE_THRESHOLD` and optional rescue in `core/retrieval.py`)

    **Designed for LLM tool use:** pass the returned `document` fields
    as context to any LLM (cloud or local) to synthesize an answer.
    """
    if not vectorstore.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Knowledge base is not ready. Ingest documents via the Knowledge Base tab first.",
        )

    # Check if collection has any documents
    if vectorstore.status().chunk_count == 0:
        return SearchResponse(
            query=req.query,
            results=[],
            total_found=0
        )

    filter_info = ""
    if req.filter_source:
        filter_info += f" | source={req.filter_source}"
    if req.filter_doc_type:
        filter_info += f" | type={req.filter_doc_type}"
    log.info(f"SEARCH | query='{req.query}' | max={req.max_results}{filter_info}")

    where = None
    if req.filter_source or req.filter_doc_type:
        conditions = []
        if req.filter_source:
            conditions.append({"source": {"$eq": req.filter_source}})
        if req.filter_doc_type:
            conditions.append({"type": {"$eq": req.filter_doc_type.lower()}})
        where = {"$and": conditions} if len(conditions) > 1 else conditions[0]

    outcome = execute_retrieval(
        query=req.query,
        max_results=req.max_results,
        where=where,
        query_variants=req.query_variants or None,
    )
    sources = list({r.source for r in outcome.results})
    log.info(
        "SEARCH done | "
        f"status={outcome.status} | "
        f"results={len(outcome.results)} | "
        f"sources={sources} | total_ms={outcome.metadata.total_ms}"
    )

    # For no_match the backend still returns ranked candidates for debugging.
    # The UI should show them with a clear low-confidence warning rather than
    # silently presenting them as authoritative results.
    display_results = outcome.results if outcome.status == "ok" else []
    debug_results   = outcome.results if outcome.status != "ok" else []

    chunks = [
        ChunkResult(
            document     = r.document,
            source       = r.source,
            doc_type     = r.doc_type,
            page         = r.page,
            vector_score = r.vector_score,
            rerank_score = r.rerank_score,
            chunk_id     = r.chunk_id,
        )
        for r in display_results
    ]

    debug_chunks = [
        ChunkResult(
            document     = r.document,
            source       = r.source,
            doc_type     = r.doc_type,
            page         = r.page,
            vector_score = r.vector_score,
            rerank_score = r.rerank_score,
            chunk_id     = r.chunk_id,
        )
        for r in debug_results
    ]

    return SearchResponse(
        query       = req.query,
        status      = outcome.status,
        message     = outcome.message,
        results     = chunks,
        total_found = len(chunks),
        metadata    = {
            "variant_count": outcome.metadata.variant_count,
            "variant_failures": outcome.metadata.variant_failures,
            "candidate_count": outcome.metadata.candidate_count,
            "rerank_count": outcome.metadata.rerank_count,
            "source_count": outcome.metadata.source_count,
            "retrieval_ms": outcome.metadata.retrieval_ms,
            "rerank_ms": outcome.metadata.rerank_ms,
            "total_ms": outcome.metadata.total_ms,
            "top_score": outcome.metadata.top_score,
            "used_rescue": outcome.metadata.used_rescue,
        },
        debug_results = [c.model_dump() for c in debug_chunks],
    )
