"""
api/routes/ingest.py
--------------------
Strict temporary-upload ingestion flow used by the UI Knowledge Base page.

Lifecycle:
  upload -> staging (vector_db/uploads) -> manual ingest start -> index -> delete staged files on success
  If ingest fails, staged files are preserved for retry.

Endpoints
---------
  POST /api/ingest/upload            Stage uploaded files (temporary only)
  GET  /api/ingest/files             List indexed + pending staged files
  POST /api/ingest/start             Ingest staged files into vector DB
  GET  /api/ingest/job               Poll running job status/logs
  DELETE /api/ingest/files/{filename}Delete file from staging or index
  POST /api/ingest/clean             Wipe vector DB + BM25 + staging
  POST /api/ingest/reload            Hot-reload vectorstore from disk
"""

from __future__ import annotations

import os
import sys
import hashlib
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from core.logger import log

router = APIRouter(prefix="/api/ingest", tags=["ingest"])

ROOT        = Path(__file__).parent.parent.parent
UPLOADS_DIR = ROOT / "vector_db" / "uploads"   # staging area — cleared after ingest

_lock = threading.Lock()
_job: dict = {
    "running":     False,
    "status":      "idle",   # idle | running | done | error
    "logs":        [],
    "started_at":  None,
    "finished_at": None,
}


def _find_python() -> str:
    for venv in (".venv", "venv"):
        for sub in ("Scripts", "bin"):
            for exe in ("python.exe", "python"):
                p = ROOT / venv / sub / exe
                if p.exists():
                    return str(p)
    return sys.executable


def _run_job(clean_first: bool, formats: list[str] | None, staged_paths: list[str]) -> None:
    with _lock:
        _job.update(running=True, status="running",
                    logs=[], started_at=time.time(), finished_at=None)

    log.info(
        f"INGEST job started | clean_first={clean_first} | "
        f"files={len(staged_paths)} | formats={','.join(formats) if formats else 'all'}"
    )
    exit_code = 1
    try:
        env = os.environ.copy()
        if clean_first:
            env["INGEST_CLEAN_FIRST"] = "true"
        if formats:
            env["INGEST_FORMATS"] = ",".join(formats)
        if staged_paths:
            env["INGEST_FILES"] = ",".join(staged_paths)

        proc = subprocess.Popen(
            [_find_python(), "ingestor/build_db.py"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )

        for line in proc.stdout:                      # type: ignore[union-attr]
            stripped = line.rstrip()
            if stripped:
                with _lock:
                    _job["logs"].append(stripped)

        proc.wait()
        exit_code = proc.returncode

    except Exception as exc:
        with _lock:
            _job["logs"].append(f"ERROR: {exc}")

    final_status = "done" if exit_code == 0 else "error"

    # Delete staged files after successful ingestion — ChromaDB is the only store
    if final_status == "done" and staged_paths:
        for p in staged_paths:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass

    # Hot-reload the vectorstore so searches pick up new content immediately
    if final_status == "done":
        try:
            from core import vectorstore
            vectorstore.db.load()
            with _lock:
                _job["logs"].append("Vectorstore reloaded — new chunks are searchable.")
        except Exception as exc:
            with _lock:
                _job["logs"].append(f"Reload warning: {exc}")

    if final_status == "done":
        log.info("INGEST job done — vectorstore reloaded")
    else:
        log.error(f"INGEST job failed | exit_code={exit_code}")

    with _lock:
        _job.update(running=False, status=final_status, finished_at=time.time())


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.post("/upload")
async def upload_files(files: List[UploadFile] = File(...)):
    """
    Save uploaded files to the staging area (vector_db/uploads/).
    Files stay there until the user clicks Ingest, then they are processed
    and deleted — ChromaDB is the only permanent store.
    """
    from ingestor.parse_files import SUPPORTED_EXTENSIONS

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    saved    = []
    rejected = []

    for upload in files:
        ext = Path(upload.filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            rejected.append(upload.filename)
            continue

        safe_name = Path(upload.filename).name
        dest = UPLOADS_DIR / safe_name

        # Avoid overwriting: append _1, _2, … if the name is already taken
        if dest.exists():
            stem, suffix = dest.stem, dest.suffix
            i = 1
            while dest.exists():
                dest = UPLOADS_DIR / f"{stem}_{i}{suffix}"
                i += 1

        content = await upload.read()
        dest.write_bytes(content)
        log.info(f"UPLOAD staged: {dest.name} ({len(content):,} bytes)")
        saved.append({"original_filename": upload.filename, "saved_as": dest.name})

    return {
        "flow": "temporary_upload",
        "uploaded": saved,
        "rejected": rejected,
        "staged_count": len(saved),
    }


@router.get("/files")
def list_files():
    """
    Return two groups:
      - 'indexed'  — unique source names already in ChromaDB
      - 'pending'  — files sitting in the upload staging area, not yet ingested
    """
    from core import vectorstore
    from ingestor.parse_files import SUPPORTED_EXTENSIONS

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    # ── Indexed: pull unique sources from ChromaDB metadata ────────────────────
    indexed_sources: dict[str, dict] = {}   # name -> {doc_hash, chunk_count}
    indexed_hashes:  set[str]        = set()

    if vectorstore.is_ready():
        try:
            data = vectorstore.db._collection.get(include=["metadatas"])
            for m in data["metadatas"]:
                src  = m.get("source", "")
                hsh  = m.get("doc_hash", "")
                if not src:
                    continue
                if src not in indexed_sources:
                    indexed_sources[src] = {"doc_hash": hsh, "chunk_count": 0}
                indexed_sources[src]["chunk_count"] += 1
                indexed_hashes.add(hsh)
        except Exception:
            pass

    files = []

    for name, info in sorted(indexed_sources.items()):
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        files.append({
            "name":        name,
            "ext":         ext,
            "size_kb":     None,
            "doc_hash":    info["doc_hash"],
            "chunk_count": info["chunk_count"],
            "status":      "indexed",
        })

    # ── Pending: files in staging dir not yet in the index ────────────────────
    for f in sorted(UPLOADS_DIR.rglob("*")):
        if not f.is_file():
            continue
        if f.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        doc_hash = hashlib.md5(f.read_bytes()).hexdigest()[:12]
        # Skip if a file with the same hash is already indexed
        if doc_hash in indexed_hashes:
            f.unlink(missing_ok=True)   # clean up duplicate
            continue
        files.append({
            "name":        f.name,
            "ext":         f.suffix.lower().lstrip("."),
            "size_kb":     round(f.stat().st_size / 1024, 1),
            "doc_hash":    doc_hash,
            "chunk_count": None,
            "status":      "pending",
        })

    return {"files": files}


class StartRequest(BaseModel):
    formats:     Optional[list[str]] = None
    clean_first: bool = False


@router.post("/start")
def start_ingest(req: StartRequest):
    """
    Ingest all files currently in the staging area.
    Returns 400 if there is nothing staged (and clean_first is False).
    Returns 409 if a job is already running.
    """
    with _lock:
        if _job["running"]:
            raise HTTPException(status_code=409, detail="Ingestion already running.")

    from ingestor.parse_files import SUPPORTED_EXTENSIONS

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    staged = [
        str(f) for f in sorted(UPLOADS_DIR.rglob("*"))
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]

    if not staged and not req.clean_first:
        raise HTTPException(
            status_code=400,
            detail="No files are staged for ingestion. Upload files first.",
        )

    log.info(
        f"INGEST start requested | clean_first={req.clean_first} | "
        f"staged={len(staged)} files | formats={','.join(req.formats) if req.formats else 'all'}"
    )

    thread = threading.Thread(
        target=_run_job,
        args=(req.clean_first, req.formats, staged),
        daemon=True,
    )
    thread.start()
    return {
        "status": "started",
        "flow": "temporary_upload",
        "file_count": len(staged),
        "cleanup_on_success": True,
        "keep_on_failure": True,
    }


@router.get("/job")
def job_status():
    """Return current job state and all accumulated log lines."""
    with _lock:
        return dict(_job)


@router.delete("/files/{filename}")
def delete_file(filename: str):
    """
    Remove a file from the index (delete all its chunks from ChromaDB + BM25)
    or from the staging area if it hasn't been ingested yet.
    """
    with _lock:
        if _job["running"]:
            raise HTTPException(
                status_code=409,
                detail="Ingestion is running — wait for it to finish first.",
            )

    # ── Delete from staging if present ────────────────────────────────────────
    staged_file = UPLOADS_DIR / filename
    if staged_file.exists():
        staged_file.unlink()
        log.info(f"INGEST delete staged: {filename}")
        return {"status": "deleted", "from": "staging"}

    # ── Delete from ChromaDB ───────────────────────────────────────────────────
    import chromadb, pickle
    from core import config, vectorstore
    from core.vectorstore import bump_kb_revision_marker

    if not vectorstore.is_ready():
        raise HTTPException(status_code=503, detail="Vector store not ready.")

    try:
        vectorstore.db._collection.delete(where={"source": {"$eq": filename}})
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"ChromaDB delete failed: {exc}")

    # Rebuild BM25 from remaining corpus
    try:
        from rank_bm25 import BM25Okapi
        from core.vectorstore import _tokenize_for_bm25

        all_data = vectorstore.db._collection.get(include=["documents", "metadatas"])
        docs  = all_data["documents"]
        metas = all_data["metadatas"]
        ids   = all_data["ids"]

        bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
        if docs:
            tokenized = [_tokenize_for_bm25(d) for d in docs]
            payload   = {"index": BM25Okapi(tokenized), "documents": docs,
                         "metadatas": metas, "ids": ids}
            with open(bm25_path, "wb") as fh:
                pickle.dump(payload, fh)
        else:
            bm25_path.unlink(missing_ok=True)
    except Exception as exc:
        log.warning(f"BM25 rebuild after delete failed: {exc}")

    bump_kb_revision_marker()
    vectorstore.db.load()

    log.info(f"INGEST delete indexed: {filename}")
    return {"status": "deleted", "from": "index"}


@router.post("/clean")
def clean_database():
    """
    Wipe the vector DB collection, BM25 index, and staging area.
    Resets the in-memory vectorstore.
    """
    with _lock:
        if _job["running"]:
            raise HTTPException(
                status_code=409,
                detail="Ingestion is running — wait for it to finish first.",
            )

    import chromadb
    from core import config, vectorstore
    from core.vectorstore import bump_kb_revision_marker

    client = chromadb.PersistentClient(path=str(config.active_vector_db_path()))
    try:
        client.delete_collection(config.active_collection_name())
    except Exception:
        pass

    bm25_path = config.active_vector_db_path() / "bm25_index.pkl"
    if bm25_path.exists():
        bm25_path.unlink()

    # Wipe staging area too
    if UPLOADS_DIR.exists():
        shutil.rmtree(UPLOADS_DIR, ignore_errors=True)

    bump_kb_revision_marker()
    vectorstore.db._collection   = None
    vectorstore.db._bm25_payload = None
    vectorstore.db._source_files = []
    vectorstore.db.load()

    with _lock:
        _job.update(status="idle", logs=[], started_at=None, finished_at=None)

    log.info("INGEST clean done — vector DB, BM25 index, and staging area wiped")
    return {"status": "cleaned"}


@router.post("/reload")
def reload_vectorstore():
    """Hot-reload the vectorstore from disk without restarting the API."""
    from core import vectorstore
    ok = vectorstore.db.load()
    return {"status": "ok" if ok else "error",
            "chunks": vectorstore.db._collection.count() if vectorstore.is_ready() else 0}
