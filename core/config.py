"""
core/config.py
--------------
Centralized configuration manager using python-dotenv.
Allows overriding defaults via environment variables.
"""

import os
import warnings
from pathlib import Path
from dotenv import load_dotenv

# Load variables from .env file if it exists
load_dotenv()


def _parse_positive_int_env(var_name: str, raw: str | None, default: int) -> int:
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        warnings.warn(
            f"{var_name} invalid integer {raw!r}; using default {default}",
            UserWarning,
            stacklevel=2,
        )
        return default
    if value <= 0:
        warnings.warn(
            f"{var_name} must be > 0 (got {value}); using default {default}",
            UserWarning,
            stacklevel=2,
        )
        return default
    return value


def _parse_positive_float_env(var_name: str, raw: str | None, default: float) -> float:
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        warnings.warn(
            f"{var_name} invalid float {raw!r}; using default {default}",
            UserWarning,
            stacklevel=2,
        )
        return default
    if value <= 0:
        warnings.warn(
            f"{var_name} must be > 0 (got {value}); using default {default}",
            UserWarning,
            stacklevel=2,
        )
        return default
    return value


_MAX_INGEST_CHUNK_TOKENS = 32768

_INGEST_CHUNK_SIZE_RAW = os.getenv("INGEST_CHUNK_SIZE_TOKENS", "512")
INGEST_CHUNK_SIZE_TOKENS = _parse_positive_int_env(
    "INGEST_CHUNK_SIZE_TOKENS", _INGEST_CHUNK_SIZE_RAW, 512,
)
if INGEST_CHUNK_SIZE_TOKENS > _MAX_INGEST_CHUNK_TOKENS:
    warnings.warn(
        f"INGEST_CHUNK_SIZE_TOKENS={INGEST_CHUNK_SIZE_TOKENS} exceeds {_MAX_INGEST_CHUNK_TOKENS}; clamping.",
        UserWarning,
        stacklevel=2,
    )
    INGEST_CHUNK_SIZE_TOKENS = _MAX_INGEST_CHUNK_TOKENS

_MIN_INGEST_CHUNK_TOKENS = 16
if INGEST_CHUNK_SIZE_TOKENS < _MIN_INGEST_CHUNK_TOKENS:
    warnings.warn(
        f"INGEST_CHUNK_SIZE_TOKENS={INGEST_CHUNK_SIZE_TOKENS} below {_MIN_INGEST_CHUNK_TOKENS}; clamping.",
        UserWarning,
        stacklevel=2,
    )
    INGEST_CHUNK_SIZE_TOKENS = _MIN_INGEST_CHUNK_TOKENS

_INGEST_OVERLAP_RAW = os.getenv("INGEST_CHUNK_OVERLAP_TOKENS", "50")
INGEST_CHUNK_OVERLAP_TOKENS = _parse_positive_int_env(
    "INGEST_CHUNK_OVERLAP_TOKENS", _INGEST_OVERLAP_RAW, 64,
)
if INGEST_CHUNK_OVERLAP_TOKENS >= INGEST_CHUNK_SIZE_TOKENS:
    adjusted = max(0, INGEST_CHUNK_SIZE_TOKENS - 1)
    warnings.warn(
        f"INGEST_CHUNK_OVERLAP_TOKENS must be < INGEST_CHUNK_SIZE_TOKENS "
        f"(got overlap={INGEST_CHUNK_OVERLAP_TOKENS}, size={INGEST_CHUNK_SIZE_TOKENS}); "
        f"using overlap={adjusted}",
        UserWarning,
        stacklevel=2,
    )
    INGEST_CHUNK_OVERLAP_TOKENS = adjusted

_INGEST_MIN_CHARS_RAW = os.getenv("INGEST_MIN_CHUNK_CHARS", "40")
INGEST_MIN_CHUNK_CHARS = _parse_positive_int_env(
    "INGEST_MIN_CHUNK_CHARS", _INGEST_MIN_CHARS_RAW, 40,
)

# Hugging Face offline (air-gapped): use cache/local paths only; no Hub requests
HF_OFFLINE = os.getenv("HF_OFFLINE", "false").strip().lower() in ("1", "true", "yes")

# Base Paths
PROJECT_ROOT = Path(__file__).parent.parent
LOG_DIR = PROJECT_ROOT / os.getenv("LOG_DIR", "logs")

# Database Paths
VECTOR_DB_PATH = PROJECT_ROOT / os.getenv("VECTOR_DB_PATH", "vector_db")
CLOUD_VECTOR_DB_PATH = PROJECT_ROOT / os.getenv("CLOUD_VECTOR_DB_PATH", "vector_db_cloud")
KNOWLEDGE_BASE_PATH = PROJECT_ROOT / os.getenv("KNOWLEDGE_BASE_PATH", "knowledge_base")

# Database & Model config
from core.model_setup import resolve_model_path

COLLECTION_NAME = os.getenv("COLLECTION_NAME", "rfp_knowledge")
CLOUD_COLLECTION_NAME = os.getenv("CLOUD_COLLECTION_NAME", "rfp_knowledge_cloud")
EMBEDDING_MODEL = resolve_model_path(
    PROJECT_ROOT,
    os.getenv("EMBEDDING_MODEL", "models/bge-base-en-v1.5"),
)
RERANKER_MODEL = resolve_model_path(
    PROJECT_ROOT,
    os.getenv("RERANKER_MODEL", "models/bge-reranker-base"),
)
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local").strip().lower()
RERANK_PROVIDER = os.getenv("RERANK_PROVIDER", "local").strip().lower()
RETRIEVAL_PRESET = os.getenv("RETRIEVAL_PRESET", "recommended").strip().lower()
RERANKER_LOAD_IN_4BIT = os.getenv("RERANKER_LOAD_IN_4BIT", "false").strip().lower() in ("1", "true", "yes")
RERANKER_LOAD_IN_8BIT = os.getenv("RERANKER_LOAD_IN_8BIT", "false").strip().lower() in ("1", "true", "yes")
RERANKER_QUANT_TYPE   = os.getenv("RERANKER_QUANT_TYPE", "nf4")
RERANKER_DEVICE_MAP   = os.getenv("RERANKER_DEVICE_MAP", "auto")

# Local SentenceTransformer embedding style: auto | qwen3 | bge | plain
# auto: infer from model id ("bge" -> BGE retrieval prompts, "qwen" -> Qwen3 prompts, else plain).
LOCAL_EMBEDDING_FAMILY = os.getenv("LOCAL_EMBEDDING_FAMILY", "bge").strip().lower()

# Local rerank implementation: auto | qwen_generative | cross_encoder
# auto: cross_encoder for BGE / cross-encoder model ids; else Qwen yes/no causal path.
LOCAL_RERANKER_BACKEND = os.getenv("LOCAL_RERANKER_BACKEND", "cross_encoder").strip().lower()

# Hybrid retrieval: candidates per query variant and reranker pool sizing
VECTOR_FETCH_PER_QUERY  = int(os.getenv("VECTOR_FETCH_PER_QUERY", "10"))
RERANK_POOL_MULTIPLIER  = int(os.getenv("RERANK_POOL_MULTIPLIER", "4"))

# Weighted reciprocal rank fusion (dense vs sparse rank lists)
RRF_K               = int(os.getenv("RRF_K", "60"))
RRF_WEIGHT_DENSE    = float(os.getenv("RRF_WEIGHT_DENSE", "1.0"))
RRF_WEIGHT_SPARSE   = float(os.getenv("RRF_WEIGHT_SPARSE", "1.0"))

# Multi-query expansion: minimal | smart (local heuristics) | full (legacy templates)
QUERY_VARIANT_MODE = os.getenv("QUERY_VARIANT_MODE", "smart").strip().lower()
QUERY_LONG_WORD_THRESHOLD = _parse_positive_int_env(
    "QUERY_LONG_WORD_THRESHOLD",
    os.getenv("QUERY_LONG_WORD_THRESHOLD", "12"),
    12,
)
QUERY_VARIANT_MAX = min(
    12,
    max(
        2,
        _parse_positive_int_env(
            "QUERY_VARIANT_MAX",
            os.getenv("QUERY_VARIANT_MAX", "6"),
            6,
        ),
    ),
)


# Adaptive retrieval rescue path
RETRIEVAL_ENABLE_RESCUE = os.getenv("RETRIEVAL_ENABLE_RESCUE", "false").strip().lower() in ("1", "true", "yes")
RETRIEVAL_CONFIDENCE_THRESHOLD = _parse_positive_float_env(
    "RETRIEVAL_CONFIDENCE_THRESHOLD",
    os.getenv("RETRIEVAL_CONFIDENCE_THRESHOLD", "0.45"),
    0.45,
)
RETRIEVAL_CONFIDENCE_MARGIN = _parse_positive_float_env(
    "RETRIEVAL_CONFIDENCE_MARGIN",
    os.getenv("RETRIEVAL_CONFIDENCE_MARGIN", "0.05"),
    0.05,
)
RETRIEVAL_RESCUE_TOPN_MULTIPLIER = _parse_positive_int_env(
    "RETRIEVAL_RESCUE_TOPN_MULTIPLIER",
    os.getenv("RETRIEVAL_RESCUE_TOPN_MULTIPLIER", "2"),
    2,
)
RETRIEVAL_RESCUE_VARIANT_MODE = os.getenv("RETRIEVAL_RESCUE_VARIANT_MODE", "smart").strip().lower()

# When true, log top reranked candidates (sources, scores, short snippets) on no_match for forensics.
RETRIEVAL_LOG_NO_MATCH_CANDIDATES = os.getenv(
    "RETRIEVAL_LOG_NO_MATCH_CANDIDATES", "false"
).strip().lower() in ("1", "true", "yes")
RETRIEVAL_LOG_NO_MATCH_TOP_K = min(
    15,
    max(
        1,
        _parse_positive_int_env(
            "RETRIEVAL_LOG_NO_MATCH_TOP_K",
            os.getenv("RETRIEVAL_LOG_NO_MATCH_TOP_K", "5"),
            5,
        ),
    ),
)
RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS = min(
    2000,
    max(
        40,
        _parse_positive_int_env(
            "RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS",
            os.getenv("RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS", "200"),
            200,
        ),
    ),
)

# Reranker throughput controls (local mode)
RERANKER_MICRO_BATCH_SIZE = _parse_positive_int_env(
    "RERANKER_MICRO_BATCH_SIZE",
    os.getenv("RERANKER_MICRO_BATCH_SIZE", "8"),
    8,
)
RERANKER_MAX_CONCURRENT = _parse_positive_int_env(
    "RERANKER_MAX_CONCURRENT",
    os.getenv("RERANKER_MAX_CONCURRENT", "1"),
    1,
)

# Ingest throughput controls
INGEST_BATCH_SIZE = _parse_positive_int_env(
    "INGEST_BATCH_SIZE",
    os.getenv("INGEST_BATCH_SIZE", "32"),
    32,
)
INGEST_PARSE_WORKERS = _parse_positive_int_env(
    "INGEST_PARSE_WORKERS",
    os.getenv("INGEST_PARSE_WORKERS", "2"),
    2,
)

# Excel (.xlsx/.xls): tabular (row KV + summary, default) | pandas_gfm | markitdown (legacy)
_INGEST_EXCEL_MD_RAW = os.getenv("INGEST_EXCEL_MARKDOWN_MODE", "tabular").strip().lower()
if _INGEST_EXCEL_MD_RAW not in ("tabular", "pandas_gfm", "markitdown"):
    warnings.warn(
        f"INGEST_EXCEL_MARKDOWN_MODE={_INGEST_EXCEL_MD_RAW!r} invalid; "
        f"use tabular, pandas_gfm, or markitdown; defaulting to tabular",
        UserWarning,
        stacklevel=2,
    )
    INGEST_EXCEL_MARKDOWN_MODE = "tabular"
else:
    INGEST_EXCEL_MARKDOWN_MODE = _INGEST_EXCEL_MD_RAW

# For .xlsx only: expand merged cells in-memory (openpyxl) before tabular chunking.
INGEST_EXCEL_FLATTEN_MERGES = os.getenv(
    "INGEST_EXCEL_FLATTEN_MERGES", "true",
).strip().lower() in ("1", "true", "yes")

# Tabular row anchor: subject column repeated on every row chunk (name preferred over index).
INGEST_ANCHOR_COLUMN = os.getenv("INGEST_ANCHOR_COLUMN", "").strip() or None
_INGEST_ANCHOR_IDX_RAW = os.getenv("INGEST_ANCHOR_COLUMN_INDEX", "0").strip()
try:
    INGEST_ANCHOR_COLUMN_INDEX = int(_INGEST_ANCHOR_IDX_RAW)
except ValueError:
    warnings.warn(
        f"INGEST_ANCHOR_COLUMN_INDEX={_INGEST_ANCHOR_IDX_RAW!r} invalid; using 0",
        UserWarning,
        stacklevel=2,
    )
    INGEST_ANCHOR_COLUMN_INDEX = 0

# CrossEncoder logit bias: subtracted from raw logit before sigmoid to raise the
# effective relevance bar. With bge-reranker-base, topically adjacent but non-answering
# chunks score logit ~0-1; a bias of 1.5 pushes sigmoid(logit-1.5) below 0.5 for those
# while keeping clearly relevant chunks (logit 3+) well above threshold.
CROSS_ENCODER_LOGIT_BIAS = float(os.getenv("CROSS_ENCODER_LOGIT_BIAS", "0.25"))

# Default reranker instruction (API / MCP pass-through to reranker.rerank)
RERANK_INSTRUCTION = os.getenv(
    "RERANK_INSTRUCTION",
    "Retrieve the most relevant passage for the given question.",
)

# Cloud retrieval master gate (TIR, Gemini embed/rerank demo, Jina).
# When false, embedding and reranking always use local models.
CLOUD_INFERENCE_ENABLED = os.getenv(
    "CLOUD_INFERENCE_ENABLED", "false",
).strip().lower() in ("1", "true", "yes")

# TIR Cloud Inference Endpoints
# Leave empty to use local models (development/offline mode).
# Set both TIR_API_KEY and TIR_RERANKER_URL to enable cloud GPU reranking.
TIR_ENABLED      = os.getenv("TIR_ENABLED", "false").strip().lower() in ("1", "true", "yes")
TIR_API_KEY      = os.getenv("TIR_API_KEY",      "")
TIR_EMBED_URL    = os.getenv("TIR_EMBED_URL",    "")
TIR_RERANKER_URL = os.getenv("TIR_RERANKER_URL", "")

# Gemini demo-only online provider settings
GEMINI_ENABLE_DEMO = os.getenv("GEMINI_ENABLE_DEMO", "false").strip().lower() in ("1", "true", "yes")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-2")
GEMINI_RERANK_MODEL = os.getenv("GEMINI_RERANK_MODEL", "gemini-1.5-flash")
GEMINI_CHAT_MODEL = os.getenv("GEMINI_CHAT_MODEL", "gemini-1.5-flash")

# Jina demo-only online reranker settings
JINA_API_KEY = os.getenv("JINA_API_KEY", "")
JINA_RERANK_MODEL = os.getenv("JINA_RERANK_MODEL", "jina-reranker-v2-base-multilingual")

# LLM Answer Generation
# Configure any OpenAI-compatible provider (OpenAI, Groq, Gemini, Ollama)
# or Anthropic to enable /api/generate answer synthesis.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")   # openai | anthropic | groq | gemini | ollama
LLM_API_KEY  = os.getenv("LLM_API_KEY",  "")
LLM_MODEL    = os.getenv("LLM_MODEL",    "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")   # optional override; required for ollama
# Max completion tokens for /api/generate (UI). Provider caps may still apply.
LLM_MAX_OUTPUT_TOKENS = _parse_positive_int_env(
    "LLM_MAX_OUTPUT_TOKENS",
    os.getenv("LLM_MAX_OUTPUT_TOKENS", "8192"),
    8192,
)


def active_vector_db_path() -> Path:
    """Local index path, or separate cloud testing path when cloud inference is enabled."""
    if CLOUD_INFERENCE_ENABLED:
        return CLOUD_VECTOR_DB_PATH
    return VECTOR_DB_PATH


def active_collection_name() -> str:
    """Logical Chroma collection for the active inference stack."""
    if CLOUD_INFERENCE_ENABLED:
        return CLOUD_COLLECTION_NAME
    return COLLECTION_NAME
