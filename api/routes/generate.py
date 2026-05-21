"""
api/routes/generate.py
-----------------------
POST /api/generate — hybrid search + LLM answer synthesis.

Combines the retrieval pipeline (vectorstore + reranker) with the
configured LLM provider (core/llm.py) to return a grounded answer.
"""

import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core import vectorstore
from core.formatters import compile_xml_context
from core import llm
from core.inference.cloud_gate import InferenceStackError
from core.logger import log
from core.retrieval import execute_retrieval
from api.models import ChunkResult

router = APIRouter(prefix="/api", tags=["generate"])


class GenerateRequest(BaseModel):
    question: str
    max_results: int = Field(default=5, ge=1, le=20)


@router.post(
    "/generate",
    responses={
        400: {"description": "Invalid LLM configuration or request"},
        502: {"description": "LLM provider call failed"},
        503: {
            "description": "Knowledge base not ready or inference stack unavailable",
        },
    },
)
def generate_answer(req: GenerateRequest):
    """
    Retrieve relevant context from the knowledge base, then call the
    configured LLM to synthesize a grounded answer.

    Requires LLM_PROVIDER, LLM_API_KEY, and LLM_MODEL to be set in .env
    (configure them via the Settings UI, then restart the API).
    """
    log.info(f"GENERATE | question='{req.question[:80]}'")
    t0 = time.perf_counter()

    if not vectorstore.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Knowledge base not ready. Ingest documents via the Knowledge Base tab first.",
        )

    outcome = execute_retrieval(
        query=req.question,
        max_results=req.max_results,
    )
    ranked = outcome.results

    sources = list({r.source for r in ranked})
    log.info(
        f"GENERATE | status={outcome.status} | "
        f"retrieved {len(ranked)} chunk(s) from {len(sources)} source(s): {sources}"
    )

    if outcome.status in {"empty_kb", "no_match", "retrieval_error"}:
        return {
            "question": req.question,
            "answer": "Information not found in knowledge base.",
            "sources": sources,
            "results": [],
            "status": outcome.status,
            "message": outcome.message,
            "metadata": {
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
        }

    context = compile_xml_context(ranked)

    try:
        answer = llm.generate(req.question, context)
    except InferenceStackError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        log.error(f"GENERATE | LLM call failed: {exc}")
        raise HTTPException(status_code=502, detail=f"LLM error: {exc}")

    log.info(f"GENERATE done | {time.perf_counter() - t0:.2f}s | {len(answer)} chars")

    results = [
        ChunkResult(
            document     = r.document,
            source       = r.source,
            doc_type     = r.doc_type,
            page         = r.page,
            vector_score = r.vector_score,
            rerank_score = r.rerank_score,
            chunk_id     = r.chunk_id,
        ).model_dump()
        for r in ranked
    ]

    return {
        "question": req.question,
        "answer":   answer,
        "sources":  sources,
        "results":  results,
        "status": outcome.status,
        "message": outcome.message,
        "metadata": {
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
    }
