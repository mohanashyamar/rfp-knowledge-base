"""ingest_one_file.py
-------------------
Additive helper to ingest a single file into the local ChromaDB index.

Existing chunks from OTHER files are preserved. Only chunks from the
same source filename are replaced (upserted) to avoid duplicates.

The BM25 sparse index is rebuilt from the full collection afterwards
so hybrid search stays in sync.

Usage:
    python ingest_one_file.py "D:\\path\\to\\new_document.xlsx"
"""

import sys
import pickle
from pathlib import Path
from datetime import datetime, timezone

import chromadb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from parse_files import parse_file
from core import config
from core.chroma_collection import CHROMA_COSINE_METADATA
from core.content_fingerprint import content_fingerprint
from core.vectorstore import Qwen3EmbeddingFunction, _tokenize_for_bm25, bump_kb_revision_marker
from rank_bm25 import BM25Okapi


def main():
    if len(sys.argv) != 2:
        print("Usage: python ingest_one_file.py <path-to-file>")
        return 1

    filepath = Path(sys.argv[1])
    if not filepath.exists():
        raise FileNotFoundError(filepath)

    print(f"Ingesting file: {filepath}")
    client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))
    embed_fn = Qwen3EmbeddingFunction(config.EMBEDDING_MODEL, is_query=False)

    # Get or create the collection — never delete the whole thing
    try:
        collection = client.get_collection(
            name=config.active_collection_name(),
            embedding_function=embed_fn,
        )
        print(f"Found existing collection with {collection.count()} chunks.")
    except (chromadb.errors.NotFoundError, ValueError):
        collection = client.create_collection(
            name=config.active_collection_name(),
            embedding_function=embed_fn,
            metadata=CHROMA_COSINE_METADATA,
        )
        print("Created new collection.")

    # Remove any existing chunks from the SAME source file to avoid duplicates
    source_name = filepath.name
    try:
        existing = collection.get(where={"source": {"$eq": source_name}})
        if existing["ids"]:
            collection.delete(ids=existing["ids"])
            print(f"Removed {len(existing['ids'])} old chunks from '{source_name}'.")
    except Exception:
        pass  # No matching chunks or filter not supported — safe to continue

    # Determine next chunk_idx from existing collection
    existing_count = collection.count()
    chunk_idx = existing_count

    all_docs = []
    all_metas = []
    all_ids = []
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc_hash = content_fingerprint(filepath.read_bytes())

    for raw_text, section_meta in parse_file(str(filepath)):
        if not raw_text or not raw_text.strip():
            continue
        all_docs.append(raw_text)
        all_ids.append(f"chunk_{chunk_idx}")
        all_metas.append({
            "source": source_name,
            "type": filepath.suffix.lstrip("."),
            "page": section_meta.get("page", 1),
            "total": section_meta.get("total", 1),
            "heading": section_meta.get("heading", ""),
            "doc_hash": doc_hash,
            "ingested_at": ingested_at,
            "chunk_index": chunk_idx,
        })
        chunk_idx += 1

    if not all_docs:
        print("No chunks extracted from the file.")
        return 1

    for i in range(0, len(all_docs), 10):
        collection.add(
            documents=all_docs[i:i+10],
            metadatas=all_metas[i:i+10],
            ids=all_ids[i:i+10],
        )
        print(f"Added batch {i} to {min(i+10, len(all_docs))}.")

    # Rebuild BM25 index from the FULL collection so hybrid search stays in sync
    print("Rebuilding BM25 index from full collection...")
    full = collection.get(include=["documents", "metadatas", "ids"])
    bm25_payload = {
        "index": BM25Okapi([_tokenize_for_bm25(doc) for doc in full["documents"]]),
        "documents": full["documents"],
        "metadatas": full["metadatas"],
        "ids": full["ids"],
    }
    config.active_vector_db_path().mkdir(parents=True, exist_ok=True)
    with open(config.active_vector_db_path() / "bm25_index.pkl", "wb") as f:
        pickle.dump(bm25_payload, f)

    print(f"Finished ingesting {len(all_docs)} chunks from {source_name}.")
    print(f"Total collection size: {collection.count()} chunks.")
    bump_kb_revision_marker()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
