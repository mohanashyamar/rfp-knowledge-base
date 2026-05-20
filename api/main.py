"""
api/main.py
-----------
FastAPI application factory for the RFP Vector DB REST API.

Startup sequence:
  1. Load embedding model (`EMBEDDING_MODEL`) + BM25 sparse index
  2. Pre-warm reranker per `RERANK_PROVIDER` / `LOCAL_RERANKER_BACKEND` (e.g. CrossEncoder or Qwen3-Reranker when local)
  3. Start accepting requests

All heavy lifting is done ONCE at startup — requests are fast.
"""

from core.logger import log
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core import config
from core.inference.hf_offline import configure_hf_offline

configure_hf_offline()

# ── Ensure project root is importable ─────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))

from core import vectorstore, reranker
from api.routes import health, search, rfp, providers, config as config_route, generate, ingest, logs as logs_route


# ── Lifespan: pre-load all models at startup ───────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs once before the ASGI server accepts traffic.
    Loads embedding model + BM25 state + reranker so retrieval endpoints are ready immediately.
    """
    log.info("=" * 55)
    log.info("  RFP Vector DB API — starting up")
    log.info("=" * 55)

    ok1 = vectorstore.load()
    ok2 = reranker.preload()
    if not ok1 or not ok2 or not vectorstore.is_ready():
        detail = (
            "Embedding/reranker preload failed or vector store is not ready. "
            "The API will not accept traffic until this succeeds — check logs and configuration."
        )
        log.error(detail)
        raise RuntimeError(detail)

    log.info("All models loaded. API is ready to accept retrieval requests.")

    yield

    log.info("RFP Vector DB API shutting down.")


# ── FastAPI app ────────────────────────────────────────────────────────────────
app = FastAPI(
    title       = "RFP Knowledge Base API",
    description = (
        "Vector search API for RFP proposal automation.\n\n"
        "Exposes semantic search over indexed RFP documents. "
        "Any LLM (cloud or local) can call these endpoints as retrieval tools "
        "to ground their answers in your company's historical RFP responses.\n\n"
        "**Data stays local** — embeddings and the vector database never leave "
        "your machine. Only the search query travels over the network."
    ),
    version     = "1.0.0",
    lifespan    = lifespan,
    docs_url    = "/docs",
    redoc_url   = "/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────
# allow_credentials=False is required when allow_origins=["*"].
# Per the CORS spec you cannot combine a wildcard origin with credentials=True.
# This API uses no cookies or auth headers, so False is correct.
app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = False,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

# ── Register routers ──────────────────────────────────────────────────────────
app.include_router(health.router)
app.include_router(search.router)
app.include_router(rfp.router)
app.include_router(providers.router)
app.include_router(config_route.router)
app.include_router(generate.router)
app.include_router(ingest.router)
app.include_router(logs_route.router)


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service"    : "RFP Knowledge Base API",
        "version"    : "1.0.0",
        "docs"       : "/docs",
        "health"     : "/api/health",
        "status"     : "/api/status",
        "search"     : "POST /api/search",
        "rfp_fill"   : "POST /api/rfp/fill",
        "rfp_upload" : "POST /api/rfp/upload",
        "ingest_upload": "POST /api/ingest/upload",
        "models"     : "POST /api/providers/models",
    }
