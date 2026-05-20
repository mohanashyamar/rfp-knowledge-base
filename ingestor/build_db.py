"""
build_db.py (v4)
----------------
Document ingestion pipeline for the temporary upload staging flow.

Behaviour
---------
  Source of truth: INGEST_FILES environment variable (comma-separated paths)
  passed by the API ingestion route.

  Additive mode (default): Skips files whose doc_hash already exists in the
    collection. Only new or changed files are embedded and added.
    BM25 is rebuilt from the complete corpus every run.

  Clean rebuild: Set env INGEST_CLEAN_FIRST=true.
  Format filter: Set env INGEST_FORMATS=pdf,docx,xlsx (comma-separated).
"""

import os
import sys
import hashlib
import pickle
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

from rank_bm25 import BM25Okapi
from parse_files import parse_file, SUPPORTED_EXTENSIONS
from tqdm import tqdm
import chromadb
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    SentenceTransformersTokenTextSplitter,
)

from core import config
from core.inference.hf_offline import configure_hf_offline, hf_model_kwargs
from core.logger import log

configure_hf_offline()
from core.vectorstore import bump_kb_revision_marker

BATCH_SIZE = config.INGEST_BATCH_SIZE

HEADERS_TO_SPLIT_ON = [
    ("#",   "H1"),
    ("##",  "H2"),
    ("###", "H3"),
]


# ── Helpers ────────────────────────────────────────────────────────────────────

def _file_hash(filepath: Path) -> str:
    return hashlib.md5(filepath.read_bytes()).hexdigest()[:12]


def _build_heading(chunk_meta: dict) -> str:
    parts = [chunk_meta.get("H1", ""), chunk_meta.get("H2", ""), chunk_meta.get("H3", "")]
    return " > ".join(p for p in parts if p).strip()


def _build_embed_text(chunk_text: str, source: str, heading: str) -> str:
    if heading:
        return f"[Source: {source} | Section: {heading}]\n{chunk_text}"
    return f"[Source: {source}]\n{chunk_text}"


def _process_file_chunks(filepath_str: str) -> list[dict]:
    """
    Parse and chunk one file in a worker process.
    Returns normalized chunk payloads ready for embedding/store.
    """
    filepath = Path(filepath_str)
    output: list[dict] = []
    ext = filepath.suffix.lower()
    _excel_legacy = ext in {".xlsx", ".xls"} and config.INGEST_EXCEL_MARKDOWN_MODE in (
        "pandas_gfm", "markitdown",
    )
    is_tabular = ext in {".csv", ".xlsx", ".xls"} and not _excel_legacy

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=HEADERS_TO_SPLIT_ON,
        strip_headers=False,
    )
    fallback_tokenizer = "sentence-transformers/all-MiniLM-L6-v2"
    _splitter_kw = {"model_kwargs": hf_model_kwargs()}
    try:
        token_splitter = SentenceTransformersTokenTextSplitter(
            model_name=config.EMBEDDING_MODEL,
            chunk_size=config.INGEST_CHUNK_SIZE_TOKENS,
            chunk_overlap=config.INGEST_CHUNK_OVERLAP_TOKENS,
            **_splitter_kw,
        )
    except Exception:
        token_splitter = SentenceTransformersTokenTextSplitter(
            model_name=fallback_tokenizer,
            chunk_size=config.INGEST_CHUNK_SIZE_TOKENS,
            chunk_overlap=config.INGEST_CHUNK_OVERLAP_TOKENS,
            **_splitter_kw,
        )

    for raw_text, section_meta in parse_file(str(filepath)):
        if is_tabular:
            candidate = raw_text.strip()
            if len(candidate) < config.INGEST_MIN_CHUNK_CHARS:
                continue
            rerank_text = (section_meta.get("rerank_text") or "").strip() or candidate
            output.append({
                "embed_text": candidate,
                "rerank_text": rerank_text[:1500],
                "heading": "",
                "page": section_meta.get("page", 1),
                "total": section_meta.get("total", 1),
            })
            continue

        header_docs = header_splitter.split_text(raw_text)
        if not header_docs:
            continue
        token_chunks = token_splitter.split_documents(header_docs)
        for chunk_doc in token_chunks:
            chunk_text = chunk_doc.page_content.strip()
            if not chunk_text or len(chunk_text) < config.INGEST_MIN_CHUNK_CHARS:
                continue
            heading = _build_heading(chunk_doc.metadata)
            embed_text = _build_embed_text(chunk_text, filepath.name, heading)
            output.append({
                "embed_text": embed_text,
                "rerank_text": embed_text[:1500],
                "heading": heading,
                "page": section_meta.get("page", 1),
                "total": section_meta.get("total", 1),
            })
    return output


# ── Main ───────────────────────────────────────────────────────────────────────

def build_database():
    # ── Read run-time options from environment ──────────────────────────────────
    clean_first  = os.getenv("INGEST_CLEAN_FIRST", "false").lower() == "true"
    formats_env  = os.getenv("INGEST_FORMATS", "").strip()
    files_env    = os.getenv("INGEST_FILES",   "").strip()   # explicit file list from UI upload

    allowed_exts = (
        {f".{e.strip().lstrip('.')}" for e in formats_env.split(",") if e.strip()}
        if formats_env else None   # None = all supported formats
    )

    log.info("=" * 60)
    log.info("  RFP Knowledge Base — Document Ingestion")
    log.info(f"  Mode             : {'clean rebuild' if clean_first else 'additive'}")
    log.info(f"  Embedding model  : {config.EMBEDDING_MODEL}")
    log.info(f"  Chunk size       : {config.INGEST_CHUNK_SIZE_TOKENS} tokens")
    log.info(f"  Chunk overlap    : {config.INGEST_CHUNK_OVERLAP_TOKENS} tokens")
    if allowed_exts:
        log.info(f"  Format filter    : {', '.join(sorted(allowed_exts))}")
    log.info("=" * 60)

    # ── Discover source files ───────────────────────────────────────────────────
    # Strict mode: ingest ONLY the staged files explicitly passed by API.
    if not files_env.strip():
        log.error("INGEST_FILES is required in strict temporary-upload mode.")
        log.error("No folder scan fallback is allowed. Upload files first via /api/ingest/upload.")
        raise SystemExit(1)

    exts_to_scan = allowed_exts or SUPPORTED_EXTENSIONS
    all_files = [
        Path(p.strip()) for p in files_env.split(",") if p.strip()
    ]
    all_files = [
        f for f in all_files
        if f.exists() and f.is_file() and f.suffix.lower() in exts_to_scan
    ]
    log.info(f"  Source           : staging uploads ({len(all_files)} file(s))")

    if not all_files:
        log.warning("No matching files found to ingest.")
        return

    log.info(f"Found {len(all_files)} file(s) to consider.")

    # ── Load embedding model ────────────────────────────────────────────────────
    log.info("[1/5] Loading embedding model…")
    from core.vectorstore import Qwen3EmbeddingFunction
    embedding_fn = Qwen3EmbeddingFunction(config.EMBEDDING_MODEL, is_query=False)

    # ── Set up ChromaDB collection ──────────────────────────────────────────────
    client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))

    if clean_first:
        try:
            client.delete_collection(config.active_collection_name())
            log.info("[2/5] Cleared existing collection (clean rebuild).")
        except Exception:
            pass
        collection = client.create_collection(
            name=config.active_collection_name(),
            embedding_function=embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        existing_hashes: set[str] = set()
    else:
        # Additive: open existing collection or create a fresh one
        try:
            collection = client.get_collection(
                name=config.active_collection_name(),
                embedding_function=embedding_fn,
            )
            meta_data = collection.get(include=["metadatas"])
            existing_hashes = {
                m["doc_hash"] for m in meta_data["metadatas"] if "doc_hash" in m
            }
            log.info(
                f"[2/5] Opened existing collection — "
                f"{collection.count()} chunks, {len(existing_hashes)} unique file hashes."
            )
        except Exception:
            collection = client.create_collection(
                name=config.active_collection_name(),
                embedding_function=embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )
            existing_hashes = set()
            log.info("[2/5] Created new collection.")

    # ── Skip already-indexed files ──────────────────────────────────────────────
    new_files = [f for f in all_files if _file_hash(f) not in existing_hashes]
    skipped   = len(all_files) - len(new_files)
    if skipped:
        log.info(f"      Skipping {skipped} already-indexed file(s) (unchanged).")
    if not new_files:
        log.info("      Nothing new to index.")
        _rebuild_bm25(collection)
        bump_kb_revision_marker()
        return
    log.info(f"      Indexing {len(new_files)} new/changed file(s).")

    # ── Parse, split, enrich ────────────────────────────────────────────────────
    log.info("[3/5] Parsing/chunking worker pool ready.")
    log.info(f"[4/5] Parsing and chunking {len(new_files)} file(s)…")

    all_embed_texts: list[str]  = []
    all_metas:       list[dict] = []
    all_ids:         list[str]  = []
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Derive the next chunk_idx from how many are already in the collection
    chunk_idx = collection.count()

    file_by_path = {str(path): path for path in new_files}
    worker_count = min(len(new_files), config.INGEST_PARSE_WORKERS)
    if worker_count <= 1:
        for filepath in new_files:
            parsed_chunks = _process_file_chunks(str(filepath))
            doc_hash = _file_hash(filepath)
            for item in parsed_chunks:
                all_embed_texts.append(item["embed_text"])
                meta_row = {
                    "source": filepath.name,
                    "type": filepath.suffix.lstrip("."),
                    "page": item["page"],
                    "total": item["total"],
                    "heading": item["heading"],
                    "doc_hash": doc_hash,
                    "ingested_at": ingested_at,
                    "chunk_index": chunk_idx,
                }
                if item.get("rerank_text"):
                    meta_row["rerank_text"] = item["rerank_text"]
                all_metas.append(meta_row)
                all_ids.append(f"chunk_{chunk_idx}")
                chunk_idx += 1
    else:
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = {executor.submit(_process_file_chunks, str(path)): str(path) for path in new_files}
            for future in as_completed(futures):
                file_path = futures[future]
                filepath = file_by_path[file_path]
                doc_hash = _file_hash(filepath)
                try:
                    parsed_chunks = future.result()
                except Exception as worker_error:
                    log.error(f"  Worker failed for {filepath.name}: {worker_error}")
                    continue
                for item in parsed_chunks:
                    all_embed_texts.append(item["embed_text"])
                    meta_row = {
                        "source": filepath.name,
                        "type": filepath.suffix.lstrip("."),
                        "page": item["page"],
                        "total": item["total"],
                        "heading": item["heading"],
                        "doc_hash": doc_hash,
                        "ingested_at": ingested_at,
                        "chunk_index": chunk_idx,
                    }
                    if item.get("rerank_text"):
                        meta_row["rerank_text"] = item["rerank_text"]
                    all_metas.append(meta_row)
                    all_ids.append(f"chunk_{chunk_idx}")
                    chunk_idx += 1

    if worker_count > 1:
        # Preserve deterministic ordering for reproducible benchmark comparisons.
        merged = list(zip(all_ids, all_embed_texts, all_metas))
        merged.sort(key=lambda item: item[0])
        all_ids = [item[0] for item in merged]
        all_embed_texts = [item[1] for item in merged]
        all_metas = [item[2] for item in merged]

    log.info(f"      New chunks produced: {len(all_embed_texts)}")

    if not all_embed_texts:
        log.warning("No text extracted from new files. Check that documents are readable.")
        return

    # ── Embed and store ─────────────────────────────────────────────────────────
    log.info("[5/5] Embedding and storing…")
    for i in tqdm(range(0, len(all_embed_texts), BATCH_SIZE), desc="  Indexing batches"):
        collection.add(
            documents=all_embed_texts[i : i + BATCH_SIZE],
            metadatas=all_metas[i : i + BATCH_SIZE],
            ids=all_ids[i : i + BATCH_SIZE],
        )

    total = collection.count()
    log.info(f"      Collection now has {total} total chunks.")

    # ── Rebuild BM25 from complete corpus ───────────────────────────────────────
    _rebuild_bm25(collection)

    log.info("")
    log.info("=" * 60)
    log.info(f"  [DONE]  {len(all_embed_texts)} new chunks added  |  {total} total")
    log.info(f"  Database   : {config.active_vector_db_path()}")
    log.info(f"  Ingested at: {ingested_at}")
    log.info("=" * 60)
    bump_kb_revision_marker()


def _rebuild_bm25(collection) -> None:
    """Rebuild the BM25 sparse index from the full ChromaDB collection."""
    log.info("      Rebuilding BM25 keyword index from full corpus…")
    from core.vectorstore import _tokenize_for_bm25

    all_data = collection.get(include=["documents", "metadatas"])
    docs  = all_data["documents"]
    metas = all_data["metadatas"]
    ids   = all_data["ids"]

    if not docs:
        log.warning("      Collection is empty — BM25 index not written.")
        return

    tokenized = [_tokenize_for_bm25(d) for d in docs]
    bm25_payload = {
        "index":     BM25Okapi(tokenized),
        "documents": docs,
        "metadatas": metas,
        "ids":       ids,
    }

    bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
    with open(bm25_path, "wb") as f:
        pickle.dump(bm25_payload, f)

    log.info(f"      BM25 index written — {len(docs)} documents.")


if __name__ == "__main__":
    build_database()
