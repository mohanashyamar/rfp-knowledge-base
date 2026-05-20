"""
api/models.py
-------------
Pydantic request and response schemas for the RFP Vector DB API.

Designed with future extensibility in mind:
  - LLM provider fields exist but are optional (future use)
  - All responses include metadata fields for tracing and debugging
  - Versioned via API path prefix (/api/v1/) for breaking-change safety
"""

from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


# ── Request schemas ────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    """POST /api/search — search the vector database."""

    query: str = Field(
        ...,
        description="The question or topic to search for in the knowledge base.",
        examples=["data security policy and encryption standards"],
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of re-ranked results to return.",
    )
    # Future-ready: caller can pass query variants for multi-query expansion.
    # If empty, the server generates variants automatically.
    query_variants: list[str] = Field(
        default_factory=list,
        description="Optional additional query phrasings for higher recall.",
    )
    filter_source: str | None = Field(
        default=None,
        description="Restrict results to a specific source filename, e.g. 'rfp_2024.pdf'.",
    )
    filter_doc_type: str | None = Field(
        default=None,
        description="Restrict results to a document type, e.g. 'pdf', 'xlsx', 'docx'.",
    )


class RFPFillRequest(BaseModel):
    """POST /api/rfp/fill (JSON body variant — for pre-extracted questions)."""

    questions: list[str] = Field(
        ...,
        description="List of RFP questions to search the knowledge base for.",
        examples=[["What is your data security policy?", "Describe your team size."]],
    )
    max_results_per_question: int = Field(
        default=5,
        ge=1,
        le=20,
    )


class ProviderModelsRequest(BaseModel):
    """POST /api/providers/models — fetch available models from an LLM endpoint."""

    base_url: str = Field(
        ...,
        description="LLM provider base URL.",
        examples=[
            "http://localhost:11434/v1",
            "https://api.openai.com/v1",
            "http://192.168.1.100:8000/v1",
        ],
    )
    api_key: str = Field(
        default="",
        description="API key (leave empty for local providers like Ollama).",
    )


class GeminiModelsRequest(BaseModel):
    """POST /api/providers/gemini-models — fetch Gemini models by section."""

    api_key: str = Field(default="", description="Gemini API key.")
    kind: str = Field(
        default="chat",
        description="Requested section kind: embedding | reranking | chat",
    )


# ── Response schemas ───────────────────────────────────────────────────────────

class ChunkResult(BaseModel):
    """A single retrieved and ranked passage from the knowledge base."""

    document     : str
    source       : str   = Field(description="Source filename")
    doc_type     : str   = Field(description="File type: PDF, DOCX, XLSX, etc.")
    page         : Any   = Field(description="Page or sheet number/name")
    vector_score : float = Field(description="Cosine similarity score (0-1)")
    rerank_score : float = Field(
        description="Calibrated rerank score (sigmoid of cross-encoder logit minus bias); compare to RETRIEVAL_CONFIDENCE_THRESHOLD",
    )
    chunk_id     : str   = Field(default="", description="Stable chunk id from the vector index (e.g. chunk_0)")


class SearchResponse(BaseModel):
    """Response for POST /api/search."""

    query         : str
    status        : str = Field(description="ok | kb_not_ready | empty_kb | no_match | retrieval_error")
    message       : str = ""
    results       : list[ChunkResult]
    total_found   : int
    metadata      : dict[str, Any] = Field(default_factory=dict)
    # Low-confidence candidates (status != ok); returned for UI debug display only.
    debug_results : list[dict[str, Any]] = Field(default_factory=list)
    answer        : str | None = None
    llm_provider  : str | None = None
    llm_model     : str | None = None


class QuestionAnswer(BaseModel):
    """A single question with its retrieved context chunks."""

    question      : str
    top_source    : str | None = None
    top_confidence: float      = 0.0
    status        : str = "no_match"
    compiled_context: str | None = Field(
        default=None,
        description="Markdown+XML formatted string of all chunks, optimized for LLM prompt injection."
    )
    # Future: synthesized answer from LLM
    answer        : str | None = None


class RFPFillResponse(BaseModel):
    """Response for POST /api/rfp/fill."""

    status         : str = Field(description="ok | kb_not_ready | empty_kb | no_match | retrieval_error")
    message        : str = ""
    total_questions: int
    answered       : int        # questions with at least one chunk found
    needs_review   : int        # questions with no or low-confidence results
    results        : list[QuestionAnswer]
    metadata       : dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Response for GET /api/health."""

    status         : str        # "ok" | "degraded" | "error"
    db_ready       : bool
    chunk_count    : int
    embedding_model: str
    db_path        : str
    version        : str = "1.0.0"


class ProviderModelsResponse(BaseModel):
    """Response for POST /api/providers/models."""

    base_url      : str
    detected_type : str         # "ollama" | "openai" | "anthropic" | "generic"
    models        : list[str]
    reachable     : bool
    error         : str | None = None


class GeminiModelsResponse(BaseModel):
    """Response for POST /api/providers/gemini-models."""

    kind: str
    models: list[str]
    reachable: bool
    error: str | None = None
