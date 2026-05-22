"""
core/vectorstore.py
-------------------
Shared vector database operations used by BOTH the MCP server
and the FastAPI REST layer.

Centralised here so there is exactly ONE place to change if
we swap ChromaDB for Qdrant, Pinecone, Weaviate, etc. later.

The embedding model and collection settings are read from core/config.py.
"""

from __future__ import annotations

import pickle
import time
from dataclasses import dataclass

import chromadb

from core import config
from core.chroma_collection import CHROMA_COSINE_METADATA
from core.inference.hf_offline import hf_model_kwargs, is_hf_offline, offline_load_error_hint
from core.logger import log
from core.vectorstore_bm25 import tokenize_for_bm25
from core.vectorstore_chroma import ensure_hnsw_space_metadata, validate_collection_dimensions
from core.vectorstore_embedding import (
    Qwen3EmbeddingFunction,
    get_selected_embedding_model,
    get_selected_embedding_provider,
    resolve_local_embedding_family,
)
from core.vectorstore_fusion import (
    RrfFusionParams,
    SearchDiagnostics,
    SearchResult,
    align_sparse_chunk_ids_from_dense,
    result_fusion_key,
    similarity_from_chroma_cosine_distance,
    weighted_reciprocal_rank_fusion,
)
from core.vectorstore_kb_revision import (
    KB_REVISION_MARKER,
    bump_kb_revision_marker,
    last_synced_kb_revision,
    mark_kb_revision_synced,
    read_kb_revision_marker,
)

# Backward-compatible aliases for callers importing private names.
_tokenize_for_bm25 = tokenize_for_bm25
_align_sparse_chunk_ids_from_dense = align_sparse_chunk_ids_from_dense
_weighted_reciprocal_rank_fusion = weighted_reciprocal_rank_fusion
_resolve_local_embedding_family = resolve_local_embedding_family
_get_selected_embedding_provider = get_selected_embedding_provider
_get_selected_embedding_model = get_selected_embedding_model

DEFAULT_TOP_N = 5


@dataclass
class KBStatus:
    """Knowledge base health snapshot."""
    ready: bool
    chunk_count: int
    source_files: list[str]
    embedding_model: str
    db_path: str
    message: str = ""


class VectorStoreManager:
    """
    Singleton manager for hybrid dense (Chroma) + sparse (BM25) retrieval.
    """

    def __init__(self):
        self._collection = None
        self._models_loaded = False
        self._bm25_payload = None
        self._embed_fn_doc = None
        self._embed_fn_query = None
        self._source_files: list[str] = []
        self._selected_embedding_model = config.EMBEDDING_MODEL
        self._dimension_mismatch_message = ""

    def is_ready(self) -> bool:
        return self._models_loaded and self._collection is not None

    def _prepare_shared_embedding_model(self, provider: str) -> object | None:
        if provider == "gemini":
            if not config.GEMINI_API_KEY:
                raise RuntimeError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")
            log.info("[vectorstore] Gemini embedding configured (cloud-only, no local weights)")
            return None
        if provider == "local":
            from sentence_transformers import SentenceTransformer
            shared_st_model = SentenceTransformer(
                config.EMBEDDING_MODEL, trust_remote_code=True, **hf_model_kwargs(),
            )
            fam = resolve_local_embedding_family(config.EMBEDDING_MODEL)
            log.info("[vectorstore] Local embedding model loaded (family=%s).", fam)
            return shared_st_model
        log.info("[vectorstore] TIR endpoint configured — skipping local model load")
        return None

    def _open_or_create_collection(self, client) -> None:
        try:
            self._collection = client.get_collection(
                name=config.active_collection_name(),
                embedding_function=self._embed_fn_doc,
            )
            log.info(
                "[vectorstore] Found existing collection with %s chunks",
                self._collection.count(),
            )
        except (chromadb.errors.NotFoundError, ValueError):
            log.info(
                "[vectorstore] Creating new empty collection '%s'",
                config.active_collection_name(),
            )
            self._collection = client.create_collection(
                name=config.active_collection_name(),
                embedding_function=self._embed_fn_doc,
                metadata=CHROMA_COSINE_METADATA,
            )

    def _load_bm25_and_source_cache(self) -> None:
        bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
        if bm25_path.exists():
            with open(bm25_path, "rb") as file_handle:
                self._bm25_payload = pickle.load(file_handle)
            log.info("[vectorstore] Loaded BM25 sparse index.")
        else:
            log.info("[vectorstore] BM25 index not found. Will work without sparse search.")
        try:
            all_meta = self._collection.get(include=["metadatas"])
            self._source_files = sorted({m.get("source", "Unknown") for m in all_meta["metadatas"]})
        except (chromadb.errors.NotFoundError, ValueError, KeyError):
            self._source_files = []

    def load(self) -> bool:
        t0 = time.perf_counter()
        from core.inference.cloud_gate import assert_cloud_retrieval_configured, is_cloud_inference_enabled
        if is_cloud_inference_enabled():
            assert_cloud_retrieval_configured()
        provider = get_selected_embedding_provider()
        selected_model = get_selected_embedding_model()
        self._selected_embedding_model = selected_model
        self._dimension_mismatch_message = ""
        log.info(f"[vectorstore] Loading embedding model: {selected_model}")

        try:
            shared_st_model = self._prepare_shared_embedding_model(provider)
            self._embed_fn_doc = Qwen3EmbeddingFunction(
                config.EMBEDDING_MODEL,
                is_query=False,
                shared_model=shared_st_model,
                provider_override=provider,
            )
            self._embed_fn_query = Qwen3EmbeddingFunction(
                config.EMBEDDING_MODEL,
                is_query=True,
                shared_model=shared_st_model,
                provider_override=provider,
            )
            client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))
            self._open_or_create_collection(client)
            ok, mismatch_msg = validate_collection_dimensions(
                self._collection, self._embed_fn_query, selected_model,
            )
            if not ok:
                self._dimension_mismatch_message = mismatch_msg
                self._models_loaded = False
                return False
            self._collection = ensure_hnsw_space_metadata(
                client, self._collection, self._embed_fn_doc,
            )
            self._load_bm25_and_source_cache()
            self._models_loaded = True
            elapsed = time.perf_counter() - t0
            chunk_count = self._collection.count() if self._collection else 0
            log.info(f"[vectorstore] Ready in {elapsed:.1f}s — {chunk_count} chunks")
            mark_kb_revision_synced()
            return True
        except (OSError, RuntimeError, ValueError, ImportError) as err:
            log.error(f"[vectorstore] Unexpected load error: {err}")
            if is_hf_offline():
                log.error(f"[vectorstore] {offline_load_error_hint(selected_model)}")
            return False

    def status(self) -> KBStatus:
        if not self.is_ready():
            return KBStatus(
                ready=False, chunk_count=0, source_files=[],
                embedding_model=self._selected_embedding_model,
                db_path=str(config.active_vector_db_path()),
                message=self._dimension_mismatch_message or (
                    "Knowledge base not loaded. Upload documents via the UI and run ingest."
                ),
            )
        count = self._collection.count()
        return KBStatus(
            ready=True,
            chunk_count=count,
            source_files=self._source_files,
            embedding_model=self._selected_embedding_model,
            db_path=str(config.active_vector_db_path()),
        )

    def search_collection(self, query_texts: list[str], n_results: int,
                          where: dict | None = None) -> dict:
        """Isolated db query wrapper for cleaner exception handling."""
        query_embeddings = self._embed_fn_query(query_texts)
        kwargs: dict = {
            "query_embeddings": query_embeddings,
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        try:
            return self._collection.query(**kwargs)
        except (chromadb.errors.NotFoundError, ValueError) as err:
            log.warning(
                f"[vectorstore] Chroma query failed (collection recreated or stale handle?): {err} "
                "— reloading from disk once."
            )
            if db.load():
                kwargs["query_embeddings"] = self._embed_fn_query(query_texts)
                return self._collection.query(**kwargs)
            raise

    def search_bm25(self, query: str, n_results: int) -> list[SearchResult]:
        """Runs a sparse keyword search against the pre-computed BM25 index."""
        if not self._bm25_payload:
            return []

        tokenized_query = tokenize_for_bm25(query)
        bm25 = self._bm25_payload["index"]
        ids_list = self._bm25_payload.get("ids") or []

        scores = bm25.get_scores(tokenized_query)
        top_n_idx = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:n_results]

        results = []
        for idx in top_n_idx:
            if scores[idx] <= 0:
                continue
            doc = self._bm25_payload["documents"][idx]
            meta = self._bm25_payload["metadatas"][idx]
            chunk_id = ids_list[idx] if idx < len(ids_list) else ""
            rerank_passage = (meta.get("rerank_text") or "").strip() or doc
            results.append(SearchResult(
                document=doc,
                source=meta.get("source", "Unknown"),
                doc_type=meta.get("type", "?").upper(),
                page=meta.get("page", "?"),
                vector_score=round(float(scores[idx]), 4),
                rerank_text=rerank_passage,
                chunk_id=chunk_id,
            ))
        return results

    def count(self) -> int:
        return self._collection.count()


db = VectorStoreManager()


def sync_vectorstore_if_kb_rebuilt_externally() -> bool:
    """
    If another process updated Chroma/BM25 on disk, re-run load() so this process
    drops stale Collection object references.
    """
    current = read_kb_revision_marker()
    if current == last_synced_kb_revision():
        return True
    log.info(
        f"[vectorstore] KB disk revision changed ({last_synced_kb_revision()!r} -> {current!r}); "
        "rebinding Chroma + BM25."
    )
    return db.load()


def peek_kb_disk_summary() -> KBStatus:
    """
    Read persisted Chroma chunk count from disk without loading SentenceTransformer.
    """
    try:
        client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))
        coll = client.get_collection(name=config.active_collection_name())
        count = int(coll.count())
        bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
        hint = (
            "Embedding/rerank models still loading — semantic search will work once startup completes. "
            "Chunk count below is read directly from the vector store on disk."
        )
        if not bm25_path.exists():
            hint += " No bm25_index.pkl yet — run ingest for BM25 hybrid retrieval."
        return KBStatus(
            ready=False,
            chunk_count=count,
            source_files=[],
            embedding_model=config.EMBEDDING_MODEL,
            db_path=str(config.active_vector_db_path()),
            message=hint,
        )
    except (chromadb.errors.NotFoundError, ValueError, OSError) as err:
        return KBStatus(
            ready=False,
            chunk_count=0,
            source_files=[],
            embedding_model=config.EMBEDDING_MODEL,
            db_path=str(config.active_vector_db_path()),
            message=f"Disk peek failed ({err}). Collection may not exist until first ingest.",
        )


def is_ready() -> bool:
    return db.is_ready()


def load() -> bool:
    return db.load()


def status() -> KBStatus:
    return db.status()


from core.query_variants import expand_query_for_search, make_query_variants
from core.vectorstore_search import search, search_with_diagnostics
