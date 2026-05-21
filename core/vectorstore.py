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

from core.logger import log
import hashlib
import re
import time
import pickle
from dataclasses import dataclass
import chromadb
from chromadb import Documents, EmbeddingFunction, Embeddings

from core import config
from core.inference.hf_offline import hf_model_kwargs, is_hf_offline, offline_load_error_hint

# Written whenever ingest/clean mutates Chroma or BM25 on disk. Other processes
# (e.g. Claude Desktop MCP) compare this to their last-seen value and call load()
# so in-memory Collection handles never point at deleted Chroma UUIDs.
KB_REVISION_MARKER = ".kb_epoch"
_last_synced_kb_revision: str = ""


def read_kb_revision_marker() -> str:
    path = config.active_vector_db_path() / KB_REVISION_MARKER
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def bump_kb_revision_marker() -> None:
    """Notify all processes that the on-disk KB changed (must call after Chroma/BM25 writes)."""
    path = config.active_vector_db_path() / KB_REVISION_MARKER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(time.time_ns()), encoding="utf-8")


def _mark_kb_revision_synced() -> None:
    global _last_synced_kb_revision
    _last_synced_kb_revision = read_kb_revision_marker()


# Qwen3-Embedding uses task-specific instructions via the `prompt_name` kwarg.
# "retrieval.query" is used at query time; documents are embedded without a prompt.
QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a question, retrieve relevant passages that answer the question\nQuery: "
)
_DIMENSION_PROBE_TEXT = "__dimension_probe__"

# BAAI English BGE retrieval: prefix queries only (passages unchanged). See model card on HF.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _resolve_local_embedding_family(model_name: str | None = None) -> str:
    """
    Decide how local SentenceTransformer.encode is called.

    Values: qwen3 (Qwen3 prompt), bge (BGE query prefix), plain (no extras).
    """
    explicit = (getattr(config, "LOCAL_EMBEDDING_FAMILY", "auto") or "auto").strip().lower()
    if explicit in ("qwen3", "bge", "plain"):
        return explicit
    name = (model_name or getattr(config, "EMBEDDING_MODEL", "") or "").lower()
    if "bge" in name.replace("_", "-").replace("/", "-"):
        return "bge"
    if "qwen" in name:
        return "qwen3"
    return "plain"


def _get_selected_embedding_provider() -> str:
    from core.inference.cloud_gate import is_cloud_inference_enabled
    if not is_cloud_inference_enabled():
        return "local"
    if config.TIR_ENABLED and config.TIR_EMBED_URL and config.TIR_API_KEY:
        return "tir"
    provider = (config.EMBEDDING_PROVIDER or "local").strip().lower()
    if provider == "gemini":
        return "gemini"
    return "local"


def _get_selected_embedding_model() -> str:
    provider = _get_selected_embedding_provider()
    if provider == "gemini":
        return config.GEMINI_EMBEDDING_MODEL
    return config.EMBEDDING_MODEL


class Qwen3EmbeddingFunction(EmbeddingFunction):
    """
    ChromaDB-compatible embedding function for Qwen3-Embedding models.

    Documents are embedded without a prompt; queries use the retrieval instruction.
    The `is_query` flag distinguishes the two cases — set it before each call.

    Pass a pre-loaded SentenceTransformer via `shared_model` to avoid loading
    the same weights twice (doc vs. query instances share identical weights).
    """

    def __init__(
        self,
        model_name: str,
        is_query: bool = False,
        shared_model=None,
        provider_override: str | None = None,
    ):
        self._provider = (provider_override or _get_selected_embedding_provider()).strip().lower()
        self._gemini_model = config.GEMINI_EMBEDDING_MODEL
        self._model_name = model_name
        if self._provider == "gemini":
            self._model = shared_model
        elif self._provider == "tir":
            self._model = None
        elif shared_model is not None:
            self._model = shared_model
            self._provider = "local"
        else:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                model_name, trust_remote_code=True, **hf_model_kwargs(),
            )
            self._provider = "local"
        self._is_query = is_query

    def _embed_cloud(self, input: Documents) -> Embeddings:
        from core.inference.cloud_gate import cloud_provider_error, is_cloud_inference_enabled
        if self._provider == "tir":
            from core.embeddings import tir as tir_embeddings
            try:
                return tir_embeddings.embed_tir(list(input), self._is_query)
            except Exception as exc:
                if is_cloud_inference_enabled():
                    raise cloud_provider_error("TIR embedding", exc) from exc
                raise
        from core.embeddings import gemini as gemini_embeddings
        try:
            return gemini_embeddings.embed_gemini(
                list(input), self._is_query, self._gemini_model,
            )
        except Exception as exc:
            if is_cloud_inference_enabled():
                raise cloud_provider_error("Gemini embedding", exc) from exc
            raise

    def _embed_local(self, input: Documents) -> Embeddings:
        texts = list(input)
        embed_family = _resolve_local_embedding_family(self._model_name)
        if self._is_query:
            if embed_family == "qwen3":
                vecs = self._model.encode(
                    texts,
                    prompt=QWEN3_QUERY_INSTRUCTION,
                    normalize_embeddings=True,
                )
            elif embed_family == "bge":
                prefixed = [BGE_QUERY_PREFIX + t for t in texts]
                vecs = self._model.encode(prefixed, normalize_embeddings=True)
            else:
                vecs = self._model.encode(texts, normalize_embeddings=True)
        else:
            vecs = self._model.encode(texts, normalize_embeddings=True)
        return vecs.tolist()

    def __call__(self, input: Documents) -> Embeddings:
        if self._provider in ("tir", "gemini"):
            return self._embed_cloud(input)
        return self._embed_local(input)

    def get_embedding_dimension(self) -> int:
        vectors = self([_DIMENSION_PROBE_TEXT])
        if vectors is None or len(vectors) == 0 or len(vectors[0]) == 0:
            raise RuntimeError("Unable to infer embedding dimension from provider response.")
        return len(vectors[0])


def _tokenize_for_bm25(text: str) -> list[str]:
    """
    Tokenize text for the BM25 sparse index.

    Splits on whitespace and punctuation while also preserving
    hyphenated/underscored/slashed compounds as additional tokens,
    so both 'ISO-27001' and its parts 'iso' + '27001' match queries
    regardless of whether the query uses hyphens or spaces.

    Examples:
        'ISO-27001'    -> ['iso', '27001', 'iso-27001']
        'cloud-native' -> ['cloud', 'native', 'cloud-native']
        'SOC 2 Type II'-> ['soc', '2', 'type', 'ii']
    """
    lowered = text.lower()
    parts = re.findall(r"[a-z0-9]+", lowered)
    compounds = re.findall(r"[a-z0-9]+(?:[-_/][a-z0-9]+)+", lowered)
    return parts + compounds


DEFAULT_TOP_N = 5


def similarity_from_chroma_cosine_distance(distance: float) -> float:
    """
    Convert Chroma DB cosine distance to cosine similarity in [0, 1].

    For collections configured with ``hnsw:space: cosine`` and L2-normalized
    embeddings, Chroma uses distance such that similarity = 1 - distance.
    Values are clamped for numerical edge cases and API consistency.
    """
    raw_similarity = 1.0 - float(distance)
    return max(0.0, min(1.0, raw_similarity))


# ── Data class ─────────────────────────────────────────────────────────────────
@dataclass
class SearchResult:
    """Single ranked result from a vector search."""
    document     : str
    source       : str
    doc_type     : str
    page         : str | int
    vector_score : float          # dense: cosine similarity 0-1; post-fusion: RRF score
    rerank_score : float = 0.0    # cross-encoder score (filled by reranker)
    raw_rerank_logit: float = 0.0  # pre-sigmoid logit (debug / calibration)
    rerank_text  : str = ""       # compact passage for cross-encoder when set
    chunk_id     : str = ""


@dataclass
class SearchDiagnostics:
    """Operational metadata for a search call."""
    variant_count: int
    variant_failures: int
    candidate_count: int


def _result_fusion_key(hit: SearchResult) -> str:
    """Stable key for RRF and cross-variant deduplication."""
    if hit.chunk_id:
        return hit.chunk_id
    return hashlib.sha256(hit.document.encode("utf-8")).hexdigest()


def _merge_rrf_candidate(existing: SearchResult | None, incoming: SearchResult) -> SearchResult:
    """Keep one representative hit per fusion key; prefer non-empty chunk_id."""
    if existing is None:
        return incoming
    if incoming.chunk_id and not existing.chunk_id:
        existing.chunk_id = incoming.chunk_id
    if incoming.rerank_text and not existing.rerank_text:
        existing.rerank_text = incoming.rerank_text
    return existing


def _align_sparse_chunk_ids_from_dense(
    dense_hits: list[SearchResult], sparse_hits: list[SearchResult],
) -> None:
    """
    When BM25 payload has no ``ids`` list (legacy index), copy Chroma chunk ids
    onto sparse hits whose document text matches a dense hit (exact match).
    """
    id_by_doc = {h.document: h.chunk_id for h in dense_hits if h.chunk_id}
    for h in sparse_hits:
        if not h.chunk_id:
            cid = id_by_doc.get(h.document)
            if cid:
                h.chunk_id = cid


def _weighted_reciprocal_rank_fusion(
    dense_hits: list[SearchResult],
    sparse_hits: list[SearchResult],
    *,
    k: int,
    weight_dense: float,
    weight_sparse: float,
) -> list[SearchResult]:
    """Weighted RRF merge of dense and sparse ranked lists (distinct score scales)."""
    scores: dict[str, float] = {}
    items: dict[str, SearchResult] = {}
    for rank, hit in enumerate(dense_hits):
        key = _result_fusion_key(hit)
        scores[key] = scores.get(key, 0.0) + weight_dense * (1.0 / (k + rank))
        items[key] = _merge_rrf_candidate(items.get(key), hit)
    for rank, hit in enumerate(sparse_hits):
        key = _result_fusion_key(hit)
        scores[key] = scores.get(key, 0.0) + weight_sparse * (1.0 / (k + rank))
        items[key] = _merge_rrf_candidate(items.get(key), hit)
    ranked_keys = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    final_results: list[SearchResult] = []
    for key in ranked_keys:
        res = items[key]
        res.vector_score = round(scores[key], 4)
        final_results.append(res)
    return final_results


@dataclass
class KBStatus:
    """Knowledge base health snapshot."""
    ready          : bool
    chunk_count    : int
    source_files   : list[str]
    embedding_model: str
    db_path        : str
    message        : str = ""


class VectorStoreManager:
    """
    The Core Engine of the RFP Knowledge Base.
    
    This is a Singleton manager that orchestrates the Hybrid Search pipeline.
    It does not just query a database; it fuses Semantic Search (ChromaDB) 
    with Sparse Keyword Search (BM25) to guarantee both conceptual understanding 
    and exact keyword matching (like finding "ISO-27001" exactly).
    """
    
    def __init__(self):
        self._collection = None
        self._models_loaded = False
        self._bm25_payload = None
        self._embed_fn_doc   = None   # used at ingest time (no prompt)
        self._embed_fn_query = None   # used at query time (with retrieval instruction)
        self._source_files: list[str] = []   # cached at load time to avoid O(n) status() calls
        self._selected_embedding_model = config.EMBEDDING_MODEL
        self._dimension_mismatch_message = ""

    def is_ready(self) -> bool:
        return self._models_loaded and self._collection is not None

    def load(self) -> bool:
        t0 = time.perf_counter()
        from core.inference.cloud_gate import assert_cloud_retrieval_configured, is_cloud_inference_enabled
        if is_cloud_inference_enabled():
            assert_cloud_retrieval_configured()
        provider = _get_selected_embedding_provider()
        selected_model = _get_selected_embedding_model()
        self._selected_embedding_model = selected_model
        self._dimension_mismatch_message = ""
        log.info(f"[vectorstore] Loading embedding model: {selected_model}")

        try:
            if provider == "gemini":
                if not config.GEMINI_API_KEY:
                    raise RuntimeError("GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini.")
                shared_st_model = None
                log.info("[vectorstore] Gemini embedding configured (cloud-only, no local weights)")
            elif provider == "local":
                from sentence_transformers import SentenceTransformer
                shared_st_model = SentenceTransformer(
                    config.EMBEDDING_MODEL, trust_remote_code=True, **hf_model_kwargs(),
                )
                fam = _resolve_local_embedding_family(config.EMBEDDING_MODEL)
                log.info(f"[vectorstore] Local embedding model loaded (family={fam}).")
            else:
                shared_st_model = None
                log.info("[vectorstore] TIR endpoint configured — skipping local model load")

            provider_override = provider
            self._embed_fn_doc   = Qwen3EmbeddingFunction(
                config.EMBEDDING_MODEL,
                is_query=False,
                shared_model=shared_st_model,
                provider_override=provider_override,
            )
            self._embed_fn_query = Qwen3EmbeddingFunction(
                config.EMBEDDING_MODEL,
                is_query=True,
                shared_model=shared_st_model,
                provider_override=provider_override,
            )

            client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))

            # Try to get existing collection, create empty one if it doesn't exist
            try:
                self._collection = client.get_collection(
                    name=config.active_collection_name(),
                    embedding_function=self._embed_fn_doc,
                )
                log.info(f"[vectorstore] Found existing collection with {self._collection.count()} chunks")
            except (chromadb.errors.NotFoundError, ValueError):
                # Collection doesn't exist, create an empty one
                log.info(f"[vectorstore] Creating new empty collection '{config.active_collection_name()}'")
                self._collection = client.create_collection(
                    name=config.active_collection_name(),
                    embedding_function=self._embed_fn_doc,
                )
            count = self._collection.count()
            if count > 0:
                probe_row = self._collection.get(limit=1, include=["embeddings"])
                stored_embeddings = probe_row.get("embeddings")
                if stored_embeddings is None:
                    stored_embeddings = []
                if len(stored_embeddings) > 0 and len(stored_embeddings[0]) > 0:
                    stored_dimension = len(stored_embeddings[0])
                    active_dimension = self._embed_fn_query.get_embedding_dimension()
                    if stored_dimension != active_dimension:
                        self._dimension_mismatch_message = (
                            "Embedding dimension mismatch detected. "
                            f"Collection '{config.active_collection_name()}' expects dimension {stored_dimension}, "
                            f"but active embedding model '{selected_model}' produces dimension {active_dimension}. "
                            "Rebuild/re-ingest the vector collection after switching embedding model/provider."
                        )
                        log.error(f"[vectorstore] {self._dimension_mismatch_message}")
                        self._models_loaded = False
                        return False
            try:
                coll_meta = dict(self._collection.metadata or {})
            except (chromadb.errors.NotFoundError, AttributeError, ValueError):
                coll_meta = {}
            space = coll_meta.get("hnsw:space")
            has_space = space is not None and str(space).strip() != ""
            if has_space and str(space) != "cosine":
                log.warning(
                    f"[vectorstore] Collection hnsw:space is '{space}', not cosine — "
                    "similarity_from_chroma_cosine_distance may not match retrieval metric."
                )
            elif not has_space:
                log.warning(
                    "[vectorstore] Collection metadata has no hnsw:space — "
                    "assuming cosine for dense similarity conversion."
                )
            
            # Load Sparse BM25 Index (optional)
            bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
            if bm25_path.exists():
                with open(bm25_path, "rb") as f:
                    self._bm25_payload = pickle.load(f)
                log.info("[vectorstore] Loaded BM25 sparse index.")
            else:
                log.info("[vectorstore] BM25 index not found. Will work without sparse search.")
                
            # Cache source file list at load time so status() doesn't need to
            # pull every metadata record on each call.
            try:
                all_meta = self._collection.get(include=["metadatas"])
                self._source_files = sorted({m.get("source", "Unknown") for m in all_meta["metadatas"]})
            except (chromadb.errors.NotFoundError, ValueError, KeyError):
                self._source_files = []

            self._models_loaded = True
            elapsed = time.perf_counter() - t0
            chunk_count = self._collection.count() if self._collection else 0
            log.info(f"[vectorstore] Ready in {elapsed:.1f}s — {chunk_count} chunks")
            _mark_kb_revision_synced()
            return True
        except (OSError, RuntimeError, ValueError, ImportError) as e:
            if is_hf_offline():
                log.error(f"[vectorstore] {offline_load_error_hint(selected_model)}")
            log.error(f"[vectorstore] Unexpected load error: {e}")
            return False

    def status(self) -> KBStatus:
        if not self.is_ready():
            return KBStatus(
                ready=False, chunk_count=0, source_files=[],
                embedding_model=self._selected_embedding_model,
                db_path=str(config.active_vector_db_path()),
                message=self._dimension_mismatch_message or "Knowledge base not loaded. Upload documents via the UI and run ingest.",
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
        # Embed queries with the retrieval instruction before passing to ChromaDB.
        query_embeddings = self._embed_fn_query(query_texts)
        kwargs: dict = {
            "query_embeddings": query_embeddings,
            "n_results": n_results,
            # NOTE:
            # Some Chroma versions reject "ids" in query(include=...).
            # IDs are optional for our retrieval flow because dedupe can fallback
            # to content-hash keys when IDs are unavailable.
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
                query_embeddings = self._embed_fn_query(query_texts)
                kwargs["query_embeddings"] = query_embeddings
                return self._collection.query(**kwargs)
            raise
        
    def search_bm25(self, query: str, n_results: int) -> list[SearchResult]:
        """Runs a sparse keyword search against the pre-computed BM25 index."""
        if not self._bm25_payload:
            return []
            
        tokenized_query = _tokenize_for_bm25(query)
        bm25 = self._bm25_payload["index"]
        ids_list = self._bm25_payload.get("ids")
        if ids_list is None:
            ids_list = []
        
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

# Module-level singleton to maintain API compatibility without global mutation
db = VectorStoreManager()


def sync_vectorstore_if_kb_rebuilt_externally() -> bool:
    """
    If another process (ingest subprocess, API clean) updated Chroma/BM25 on disk,
    re-run load() so this process drops stale Collection object references.

    Safe to call often; returns immediately when the revision marker is unchanged.
    """
    global _last_synced_kb_revision
    current = read_kb_revision_marker()
    if current == _last_synced_kb_revision:
        return True
    log.info(
        f"[vectorstore] KB disk revision changed ({_last_synced_kb_revision!r} -> {current!r}); "
        "rebinding Chroma + BM25."
    )
    return db.load()


def peek_kb_disk_summary() -> KBStatus:
    """
    Read persisted Chroma chunk count from disk without loading SentenceTransformer.

    Used while `db.load()` is still running so callers (e.g. MCP status) can report
    inventory immediately. Semantic search still requires the embedding model.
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


# Proxy functions so callers don't need to be heavily refactored
def is_ready() -> bool:
    return db.is_ready()

def load() -> bool:
    return db.load()

def status() -> KBStatus:
    return db.status()


def expand_query_for_search(
    query: str,
    extra: list[str] | None = None,
    mode: str | None = None,
):
    """
    Resolve query expansion for retrieval (local heuristics when mode=smart).

    Returns QueryExpansionResult from core.query_expansion.
    """
    from core.query_expansion import QueryExpansionResult, expand_query, legacy_full_variants

    variant_mode = (mode or config.QUERY_VARIANT_MODE).strip().lower()
    if variant_mode == "minimal":
        original = " ".join(query.split()).strip()
        variants = [original] if original else []
        if extra:
            variants.extend(extra)
        seen: set[str] = set()
        out: list[str] = []
        for v in variants:
            key = v.casefold()
            if v and key not in seen:
                seen.add(key)
                out.append(v)
        return QueryExpansionResult(
            original=original,
            rerank_query=original,
            search_variants=out or [original],
        )
    if variant_mode == "full":
        variants = legacy_full_variants(query)
        if extra:
            variants.extend(extra)
        seen, out = set(), []
        for v in variants:
            key = v.casefold()
            if v and key not in seen:
                seen.add(key)
                out.append(v)
        original = " ".join(query.split()).strip()
        return QueryExpansionResult(
            original=original,
            rerank_query=original,
            search_variants=out or [original],
        )
    expansion = expand_query(query)
    if extra:
        merged = list(expansion.search_variants) + list(extra)
        seen, out = set(), []
        for v in merged:
            key = v.casefold()
            if v and key not in seen:
                seen.add(key)
                out.append(v)
        return QueryExpansionResult(
            original=expansion.original,
            rerank_query=expansion.rerank_query,
            search_variants=out[: config.QUERY_VARIANT_MAX],
        )
    return expansion


def make_query_variants(
    query: str,
    extra: list[str] | None = None,
    mode: str | None = None,
) -> list[str]:
    """
    Generate search query variants for higher recall.

    ``QUERY_VARIANT_MODE``: ``minimal`` | ``smart`` (local heuristics) | ``full`` (legacy).
    """
    return expand_query_for_search(query, extra, mode).search_variants


def search_with_diagnostics(
    queries: list[str], top_n: int = DEFAULT_TOP_N,
    where: dict | None = None,
) -> tuple[list[SearchResult], SearchDiagnostics]:
    """
    Multi-query vector search with deduplication.

    Runs each query variant against the collection, merges and deduplicates
    results, and returns a candidate pool sized for the re-ranker.

    Args:
        queries: One or more query strings (use make_query_variants()).
        top_n:   Desired final result count (after re-ranking).
                 The pool returned is top_n * RERANK_POOL_MULTIPLIER from config.
        where:   Optional ChromaDB metadata filter, e.g.
                 {"source": {"$eq": "rfp.pdf"}} or {"type": {"$eq": "pdf"}}.

    Returns:
        Deduplicated list of SearchResult objects, sorted by vector score.

    Raises:
        RuntimeError: If called before load() has been called successfully.
    """
    if not is_ready():
        raise RuntimeError("Vector store not loaded. Call vectorstore.load() first.")
    sync_vectorstore_if_kb_rebuilt_externally()
    if not is_ready():
        raise RuntimeError("Vector store not loaded after KB sync. Call vectorstore.load() first.")

    fetch_n = min(config.VECTOR_FETCH_PER_QUERY, db.count())
    pool_cap = top_n * config.RERANK_POOL_MULTIPLIER
    seen: set[str] = set()
    results: list[SearchResult] = []
    variant_failures = 0

    for q in queries:
        try:
            # 1. Dense Search (Semantic)
            res = db.search_collection(query_texts=[q], n_results=fetch_n, where=where)
            docs = res["documents"][0]
            metas = res["metadatas"][0]
            dists = res["distances"][0]
            id_rows = (res.get("ids") or [[]])[0]
            dense_hits = []
            for i, doc in enumerate(docs):
                meta = metas[i]
                dist = dists[i]
                cid = id_rows[i] if i < len(id_rows) else ""
                rerank_passage = (meta.get("rerank_text") or "").strip() or doc
                dense_hits.append(SearchResult(
                    document=doc,
                    source=meta.get("source", "Unknown"),
                    doc_type=meta.get("type", "?").upper(),
                    page=meta.get("page", "?"),
                    vector_score=round(similarity_from_chroma_cosine_distance(dist), 4),
                    rerank_text=rerank_passage,
                    chunk_id=cid or "",
                ))
                
            # 2. Sparse Search (Keyword)
            sparse_hits = db.search_bm25(query=q, n_results=fetch_n)
            if not db._bm25_payload or not db._bm25_payload.get("ids"):
                _align_sparse_chunk_ids_from_dense(dense_hits, sparse_hits)

            # 3. Hybrid Merge (weighted Reciprocal Rank Fusion)
            fused_hits = _weighted_reciprocal_rank_fusion(
                dense_hits,
                sparse_hits,
                k=config.RRF_K,
                weight_dense=config.RRF_WEIGHT_DENSE,
                weight_sparse=config.RRF_WEIGHT_SPARSE,
            )
            
            # Deduplicate across query variants
            for hit in fused_hits:
                key = _result_fusion_key(hit)
                if key not in seen:
                    seen.add(key)
                    results.append(hit)
                    
        except RuntimeError as re:
            log.error(f"[vectorstore] Engine execution error on query '{q}': {re}")
            variant_failures += 1
            continue
        except (chromadb.errors.NotFoundError, ValueError, OSError, KeyError) as e:
            log.warning(f"[vectorstore] Query variant failed '{q}': {e}")
            variant_failures += 1
            continue

    results.sort(key=lambda r: r.vector_score, reverse=True)
    bounded = results[:pool_cap]
    return bounded, SearchDiagnostics(
        variant_count=len(queries),
        variant_failures=variant_failures,
        candidate_count=len(bounded),
    )


def search(queries: list[str], top_n: int = DEFAULT_TOP_N,
           where: dict | None = None) -> list[SearchResult]:
    results, _ = search_with_diagnostics(queries, top_n=top_n, where=where)
    return results
