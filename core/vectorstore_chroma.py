"""Chroma collection metadata and dimension validation helpers."""

from __future__ import annotations

import chromadb

from core import config
from core.chroma_collection import CHROMA_COSINE_METADATA
from core.logger import log


def stored_embedding_dimension(probe_row: dict) -> int | None:
    """Return vector length from a Chroma get() probe, or None when unknown."""
    stored_embeddings = probe_row.get("embeddings")
    if stored_embeddings is None:
        return None
    if len(stored_embeddings) == 0:
        return None
    first_embedding = stored_embeddings[0]
    if hasattr(first_embedding, "shape"):
        if first_embedding.size == 0:
            return None
        return int(first_embedding.shape[-1])
    if len(first_embedding) == 0:
        return None
    return len(first_embedding)


def build_dimension_mismatch_message(
    collection_name: str,
    stored_dimension: int,
    active_dimension: int,
    selected_model: str,
) -> str:
    return (
        "Embedding dimension mismatch detected. "
        f"Collection '{collection_name}' expects dimension {stored_dimension}, "
        f"but active embedding model '{selected_model}' produces dimension {active_dimension}. "
        "Rebuild/re-ingest the vector collection after switching embedding model/provider."
    )


def validate_collection_dimensions(collection, embed_fn_query, selected_model: str) -> tuple[bool, str]:
    """
    Compare stored Chroma embedding size to the active embed function.

    Returns (ok, error_message). Empty collections skip validation.
    """
    count = collection.count()
    if count <= 0:
        return True, ""
    probe_row = collection.get(limit=1, include=["embeddings"])
    stored_dimension = stored_embedding_dimension(probe_row)
    if stored_dimension is None:
        return True, ""
    active_dimension = embed_fn_query.get_embedding_dimension()
    if stored_dimension == active_dimension:
        return True, ""
    message = build_dimension_mismatch_message(
        config.active_collection_name(),
        stored_dimension,
        active_dimension,
        selected_model,
    )
    log.error("[vectorstore] %s", message)
    return False, message


def collection_hnsw_space(collection) -> tuple[str | None, bool]:
    """Return (space value or None, has_non_empty_space_metadata)."""
    try:
        coll_meta = dict(collection.metadata or {})
    except (AttributeError, ValueError):
        coll_meta = {}
    space = coll_meta.get("hnsw:space")
    has_space = space is not None and str(space).strip() != ""
    return (str(space) if has_space else None), has_space


def recreate_empty_cosine_collection(client, name: str, embed_fn_doc):
    """Delete and recreate an empty collection with cosine HNSW metadata."""
    try:
        client.delete_collection(name)
    except (chromadb.errors.NotFoundError, ValueError):
        pass
    return client.create_collection(
        name=name,
        embedding_function=embed_fn_doc,
        metadata=CHROMA_COSINE_METADATA,
    )


def ensure_hnsw_space_metadata(client, collection, embed_fn_doc):
    """
    Ensure cosine HNSW metadata on empty collections; warn on legacy/non-cosine indexes.
    Returns the collection handle (may be recreated).
    """
    space, has_space = collection_hnsw_space(collection)
    if has_space and space == "cosine":
        return collection
    if has_space:
        log.warning(
            "[vectorstore] Collection hnsw:space is '%s', not cosine — "
            "similarity_from_chroma_cosine_distance may not match retrieval metric.",
            space,
        )
        return collection
    if collection.count() == 0:
        name = config.active_collection_name()
        collection = recreate_empty_cosine_collection(client, name, embed_fn_doc)
        log.info("[vectorstore] Recreated empty collection with hnsw:space=cosine.")
        return collection
    log.info(
        "[vectorstore] Legacy collection has no hnsw:space metadata; "
        "assuming cosine for similarity scores. Wipe Index and re-ingest to rebuild with cosine HNSW."
    )
    return collection
