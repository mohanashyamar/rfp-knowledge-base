"""Hybrid dense+sparse search orchestration (extracted from vectorstore.py)."""

from __future__ import annotations

import chromadb

from core import config
from core.logger import log

DEFAULT_TOP_N = 5


def _dense_hits_from_chroma_result(res: dict, similarity_from_distance) -> list:
    from core.vectorstore import SearchResult

    docs = res["documents"][0]
    metas = res["metadatas"][0]
    dists = res["distances"][0]
    id_rows = (res.get("ids") or [[]])[0]
    dense_hits: list[SearchResult] = []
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
            vector_score=round(similarity_from_distance(dist), 4),
            rerank_text=rerank_passage,
            chunk_id=cid or "",
        ))
    return dense_hits


def _merge_variant_hits(
    query: str,
    fetch_n: int,
    where: dict | None,
    seen: set[str],
    results: list,
) -> bool:
    from core import vectorstore as vs

    try:
        res = vs.db.search_collection(query_texts=[query], n_results=fetch_n, where=where)
        dense_hits = _dense_hits_from_chroma_result(res, vs.similarity_from_chroma_cosine_distance)
        sparse_hits = vs.db.search_bm25(query=query, n_results=fetch_n)
        if not vs.db._bm25_payload or not vs.db._bm25_payload.get("ids"):
            vs.align_sparse_chunk_ids_from_dense(dense_hits, sparse_hits)
        fused_hits = vs.weighted_reciprocal_rank_fusion(
            dense_hits,
            sparse_hits,
            vs.RrfFusionParams(
                k=config.RRF_K,
                weight_dense=config.RRF_WEIGHT_DENSE,
                weight_sparse=config.RRF_WEIGHT_SPARSE,
            ),
        )
        for hit in fused_hits:
            key = vs.result_fusion_key(hit)
            if key not in seen:
                seen.add(key)
                results.append(hit)
        return False
    except RuntimeError as re:
        log.error("[vectorstore] Engine execution error on query '%s': %s", query, re)
        return True
    except (chromadb.errors.NotFoundError, ValueError, OSError, KeyError) as exc:
        log.warning("[vectorstore] Query variant failed '%s': %s", query, exc)
        return True


def search_with_diagnostics(
    queries: list[str],
    top_n: int = DEFAULT_TOP_N,
    where: dict | None = None,
):
    from core import vectorstore as vs

    if not vs.is_ready():
        raise RuntimeError("Vector store not loaded. Call vectorstore.load() first.")
    vs.sync_vectorstore_if_kb_rebuilt_externally()
    if not vs.is_ready():
        raise RuntimeError("Vector store not loaded after KB sync. Call vectorstore.load() first.")

    fetch_n = min(config.VECTOR_FETCH_PER_QUERY, vs.db.count())
    pool_cap = top_n * config.RERANK_POOL_MULTIPLIER
    seen: set[str] = set()
    results: list[vs.SearchResult] = []
    variant_failures = 0

    for q in queries:
        if _merge_variant_hits(q, fetch_n, where, seen, results):
            variant_failures += 1

    results.sort(key=lambda r: r.vector_score, reverse=True)
    bounded = results[:pool_cap]
    return bounded, vs.SearchDiagnostics(
        variant_count=len(queries),
        variant_failures=variant_failures,
        candidate_count=len(bounded),
    )


def search(queries: list[str], top_n: int = DEFAULT_TOP_N, where: dict | None = None):
    results, _ = search_with_diagnostics(queries, top_n=top_n, where=where)
    return results
