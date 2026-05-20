"""
api/routes/health.py
--------------------
GET /api/health  — liveness + DB readiness check
GET /api/status  — detailed knowledge base info
"""

from fastapi import APIRouter
from core import vectorstore
from api.models import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health():
    """
    Returns server liveness and vector database readiness.

    Use this as a readiness probe before sending RFP queries.
    """
    kb = vectorstore.status()
    return HealthResponse(
        status          = "ok" if kb.ready else "degraded",
        db_ready        = kb.ready,
        chunk_count     = kb.chunk_count,
        embedding_model = kb.embedding_model,
        db_path         = kb.db_path,
    )


@router.get("/status", summary="Knowledge base details")
async def status():
    """
    Returns detailed knowledge base information including
    indexed source documents and configuration.
    """
    kb = vectorstore.status()
    return {
        "ready"          : kb.ready,
        "chunk_count"    : kb.chunk_count,
        "source_files"   : kb.source_files,
        "document_count" : len(kb.source_files),
        "embedding_model": kb.embedding_model,
        "db_path"        : kb.db_path,
        "message"        : kb.message or "Knowledge base is ready.",
    }
