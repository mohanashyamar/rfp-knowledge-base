"""Search result types and dense/sparse reciprocal-rank fusion."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass
class SearchResult:
    """Single ranked result from a vector search."""
    document: str
    source: str
    doc_type: str
    page: str | int
    vector_score: float
    rerank_score: float = 0.0
    raw_rerank_logit: float = 0.0
    rerank_text: str = ""
    chunk_id: str = ""


@dataclass
class SearchDiagnostics:
    """Operational metadata for a search call."""
    variant_count: int
    variant_failures: int
    candidate_count: int


@dataclass(frozen=True)
class RrfFusionParams:
    """Weighted reciprocal-rank fusion tuning."""
    k: int
    weight_dense: float
    weight_sparse: float


def similarity_from_chroma_cosine_distance(distance: float) -> float:
    """
    Convert Chroma DB cosine distance to cosine similarity in [0, 1].

    For collections configured with ``hnsw:space: cosine`` and L2-normalized
    embeddings, Chroma uses distance such that similarity = 1 - distance.
    """
    raw_similarity = 1.0 - float(distance)
    return max(0.0, min(1.0, raw_similarity))


def result_fusion_key(hit: SearchResult) -> str:
    """Stable key for RRF and cross-variant deduplication."""
    if hit.chunk_id:
        return hit.chunk_id
    return hashlib.sha256(hit.document.encode("utf-8")).hexdigest()


def merge_rrf_candidate(existing: SearchResult | None, incoming: SearchResult) -> SearchResult:
    """Keep one representative hit per fusion key; prefer non-empty chunk_id."""
    if existing is None:
        return incoming
    if incoming.chunk_id and not existing.chunk_id:
        existing.chunk_id = incoming.chunk_id
    if incoming.rerank_text and not existing.rerank_text:
        existing.rerank_text = incoming.rerank_text
    return existing


def align_sparse_chunk_ids_from_dense(
    dense_hits: list[SearchResult], sparse_hits: list[SearchResult],
) -> None:
    """
    When BM25 payload has no ``ids`` list (legacy index), copy Chroma chunk ids
    onto sparse hits whose document text matches a dense hit (exact match).
    """
    id_by_doc = {h.document: h.chunk_id for h in dense_hits if h.chunk_id}
    for hit in sparse_hits:
        if hit.chunk_id:
            continue
        chunk_id = id_by_doc.get(hit.document)
        if chunk_id:
            hit.chunk_id = chunk_id


def weighted_reciprocal_rank_fusion(
    dense_hits: list[SearchResult],
    sparse_hits: list[SearchResult],
    params: RrfFusionParams,
) -> list[SearchResult]:
    """Weighted RRF merge of dense and sparse ranked lists (distinct score scales)."""
    scores: dict[str, float] = {}
    items: dict[str, SearchResult] = {}
    for rank, hit in enumerate(dense_hits):
        key = result_fusion_key(hit)
        scores[key] = scores.get(key, 0.0) + params.weight_dense * (1.0 / (params.k + rank))
        items[key] = merge_rrf_candidate(items.get(key), hit)
    for rank, hit in enumerate(sparse_hits):
        key = result_fusion_key(hit)
        scores[key] = scores.get(key, 0.0) + params.weight_sparse * (1.0 / (params.k + rank))
        items[key] = merge_rrf_candidate(items.get(key), hit)
    ranked_keys = sorted(scores.keys(), key=lambda item_key: scores[item_key], reverse=True)
    final_results: list[SearchResult] = []
    for key in ranked_keys:
        res = items[key]
        res.vector_score = round(scores[key], 4)
        final_results.append(res)
    return final_results
