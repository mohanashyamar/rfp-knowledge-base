"""
tools/model-manager/server.py
------------------------------
Standalone FastAPI backend for the Model Manager UI.
Downloads HuggingFace models and uploads them to E2E EOS (S3-compatible) storage.

Run:
    cd tools/model-manager
    pip install fastapi uvicorn boto3 huggingface_hub requests
    python server.py
"""

import os
import re
import shutil
import asyncio
import threading
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import boto3
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests

# ── Configuration ──────────────────────────────────────────────────────────────
DOWNLOADS_DIR = Path(__file__).parent / "downloads"
DOWNLOADS_DIR.mkdir(exist_ok=True)
_INDEX_HTML = Path(__file__).parent / "index.html"
_HF_MODEL_ID_RE = re.compile(r"^[\w.\-]+/[\w.\-]+$")

app = FastAPI(title="HF → E2E Model Manager")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── State ──────────────────────────────────────────────────────────────────────
jobs: dict[str, dict] = {}  # job_id → {status, progress, message, logs}


# ── Schemas ────────────────────────────────────────────────────────────────────
class E2EConfig(BaseModel):
    access_key: str
    secret_key: str
    bucket_name: str
    endpoint_url: str = "https://objectstore.e2enetworks.net"
    bucket_owner: Optional[str] = None  # ExpectedBucketOwner for S3 bucket verification

class DownloadRequest(BaseModel):
    model_id: str          # e.g. "nvidia/NV-Embed-v1"
    hf_token: Optional[str] = None
    e2e_config: Optional[E2EConfig] = None  # if set, auto-upload after download

class UploadRequest(BaseModel):
    local_model_id: str    # folder name inside downloads/
    e2e_config: E2EConfig
    prefix: str = ""       # optional S3 key prefix


# ── HuggingFace Helpers ────────────────────────────────────────────────────────
def _hf_search(query: str, token: Optional[str] = None, limit: int = 30) -> list:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    
    params = {"limit": limit, "sort": "downloads", "direction": -1}
    if query:
        params["search"] = query

    resp = requests.get(
        "https://huggingface.co/api/models",
        params=params,
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def _validate_hf_model_id(model_id: str) -> str:
    cleaned = model_id.strip()
    if not _HF_MODEL_ID_RE.fullmatch(cleaned):
        raise HTTPException(status_code=400, detail="Invalid HuggingFace model_id format.")
    return cleaned


def _hf_model_info(model_id: str, token: Optional[str] = None) -> dict:
    safe_id = quote(_validate_hf_model_id(model_id), safe="")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.get(
        f"https://huggingface.co/api/models/{safe_id}",
        headers=headers,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


# ── Background Workers ─────────────────────────────────────────────────────────
def _download_worker(job_id: str, model_id: str, hf_token: Optional[str],
                     e2e_config: Optional[E2EConfig]):
    """Download a model from HuggingFace into downloads/<model_id_safe>/"""
    from huggingface_hub import snapshot_download

    safe_name = model_id.replace("/", "--")
    dest = DOWNLOADS_DIR / safe_name

    jobs[job_id] = {"phase": "download", "status": "running", "progress": 0,
                    "message": f"Downloading {model_id}...", "logs": []}

    def log(msg):
        jobs[job_id]["logs"].append(msg)
        jobs[job_id]["message"] = msg

    try:
        log(f"Starting download of '{model_id}' from HuggingFace...")
        snapshot_download(
            repo_id=model_id,
            local_dir=str(dest),
            token=hf_token or None,
        )
        jobs[job_id]["progress"] = 50
        log(f"Download complete → {dest}")

        if e2e_config:
            _upload_to_e2e(job_id, str(dest), model_id, e2e_config, start_progress=50)
        else:
            jobs[job_id].update({"status": "done", "progress": 100,
                                   "message": "Download complete!"})

    except (OSError, ValueError, RuntimeError) as exc:
        jobs[job_id].update({"status": "error", "message": str(exc)})
        log(f"ERROR: {exc}")


def _upload_worker(job_id: str, local_model_id: str, e2e_config: E2EConfig, prefix: str):
    safe_name = local_model_id.replace("/", "--")
    local_path = DOWNLOADS_DIR / safe_name
    if not local_path.exists():
        jobs[job_id] = {"status": "error", "message": f"Folder not found: {local_path}",
                         "progress": 0, "logs": []}
        return

    jobs[job_id] = {"phase": "upload", "status": "running", "progress": 0,
                    "message": "Starting upload...", "logs": []}
    _upload_to_e2e(job_id, str(local_path), local_model_id, e2e_config,
                   prefix=prefix, start_progress=0)


def _upload_to_e2e(job_id: str, local_dir: str, _model_id: str,
                   cfg: E2EConfig, prefix: str = "", start_progress: int = 0):
    def log(msg):
        jobs[job_id]["logs"].append(msg)
        jobs[job_id]["message"] = msg

    try:
        s3 = boto3.client(
            "s3",
            aws_access_key_id=cfg.access_key,
            aws_secret_access_key=cfg.secret_key,
            endpoint_url=cfg.endpoint_url,
        )

        all_files = [p for p in Path(local_dir).rglob("*") if p.is_file()]
        total = len(all_files)
        log(f"Uploading {total} file(s) to bucket '{cfg.bucket_name}'...")

        for i, fp in enumerate(all_files):
            rel = os.path.relpath(str(fp), local_dir)
            key = f"{prefix}/{rel}".lstrip("/") if prefix else rel
            log(f"  [{i+1}/{total}] {key}")
            extra_args = {"ExpectedBucketOwner": cfg.bucket_owner} if cfg.bucket_owner else {}
            s3.upload_file(str(fp), cfg.bucket_name, key, ExtraArgs=extra_args or None)
            jobs[job_id]["progress"] = start_progress + int((i + 1) / total * (100 - start_progress))

        jobs[job_id].update({"status": "done", "progress": 100,
                               "message": f"Successfully uploaded {total} file(s) to E2E!"})
        log("Upload complete!")

    except (ClientError, OSError, ValueError) as exc:
        jobs[job_id].update({"status": "error", "message": str(exc)})
        log(f"ERROR: {exc}")


# ── API Routes ─────────────────────────────────────────────────────────────────
@app.get("/")
async def root():
    return FileResponse(_INDEX_HTML, media_type="text/html")


@app.get("/api/search", responses={502: {"description": "HuggingFace API error"}})
async def search_models(q: str = "", token: Optional[str] = None):
    try:
        results = _hf_search(q, token)
        return {"models": [
            {
                "id": m.get("id", ""),
                "downloads": m.get("downloads", 0),
                "likes": m.get("likes", 0),
                "tags": m.get("tags", [])[:6],
                "lastModified": m.get("lastModified", ""),
                "gated": m.get("gated", False) != False,
                "private": m.get("private", False),
            }
            for m in results
        ]}
    except (requests.RequestException, ValueError, KeyError) as e:
        raise HTTPException(502, str(e))


@app.get(
    "/api/model-info",
    responses={
        400: {"description": "Invalid model_id"},
        502: {"description": "HuggingFace API error"},
    },
)
async def model_info(model_id: str, token: Optional[str] = None):
    try:
        info = _hf_model_info(model_id, token)
        siblings = info.get("siblings", [])
        total_bytes = sum(s.get("size", 0) for s in siblings if s.get("size"))
        return {
            "id": info.get("id"),
            "tags": info.get("tags", []),
            "files": len(siblings),
            "total_size_gb": round(total_bytes / 1e9, 2) if total_bytes else None,
            "siblings": [{"name": s["rfilename"], "size": s.get("size")} for s in siblings[:30]],
        }
    except (requests.RequestException, ValueError, KeyError) as e:
        raise HTTPException(502, str(e))


@app.post(
    "/api/download",
    responses={400: {"description": "Invalid model_id"}},
)
async def start_download(req: DownloadRequest):
    import uuid
    job_id = str(uuid.uuid4())[:8]
    t = threading.Thread(
        target=_download_worker,
        args=(job_id, req.model_id, req.hf_token, req.e2e_config),
        daemon=True,
    )
    t.start()
    return {"job_id": job_id}


@app.post("/api/upload")
async def start_upload(req: UploadRequest):
    import uuid
    job_id = str(uuid.uuid4())[:8]
    t = threading.Thread(
        target=_upload_worker,
        args=(job_id, req.local_model_id, req.e2e_config, req.prefix),
        daemon=True,
    )
    t.start()
    return {"job_id": job_id}


@app.get("/api/job/{job_id}", responses={404: {"description": "Job not found"}})
async def get_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Job not found")
    return jobs[job_id]


@app.get("/api/local-models")
async def list_local_models():
    if not DOWNLOADS_DIR.exists():
        return {"models": []}
    models = []
    for d in DOWNLOADS_DIR.iterdir():
        if d.is_dir():
            files = list(d.rglob("*"))
            total = sum(f.stat().st_size for f in files if f.is_file())
            models.append({
                "folder": d.name,
                "model_id": d.name.replace("--", "/"),
                "files": len([f for f in files if f.is_file()]),
                "size_gb": round(total / 1e9, 2),
            })
    return {"models": models}


@app.delete("/api/local-models/{folder_name}", responses={404: {"description": "Model not found"}})
async def delete_local_model(folder_name: str):
    path = DOWNLOADS_DIR / folder_name
    if not path.exists():
        raise HTTPException(404, "Not found")
    shutil.rmtree(str(path))
    return {"message": f"Deleted {folder_name}"}


@app.get("/api/bucket-models", responses={502: {"description": "S3 error"}})
async def list_bucket_models(access_key: str, secret_key: str,
                              bucket_name: str,
                              endpoint_url: str = "https://objectstore.e2enetworks.net",
                              bucket_owner: Optional[str] = None):
    try:
        s3 = boto3.client("s3", aws_access_key_id=access_key,
                          aws_secret_access_key=secret_key, endpoint_url=endpoint_url)
        paginator = s3.get_paginator("list_objects_v2")
        paginate_kwargs: dict = {"Bucket": bucket_name}
        if bucket_owner:
            paginate_kwargs["ExpectedBucketOwner"] = bucket_owner
        objects = []
        for page in paginator.paginate(**paginate_kwargs):
            objects.extend(page.get("Contents", []))
        return {"objects": [{"key": o["Key"], "size_mb": round(o["Size"]/1e6, 1),
                              "last_modified": str(o["LastModified"])} for o in objects[:100]]}
    except (ClientError, OSError, ValueError) as e:
        raise HTTPException(502, str(e))


if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  HuggingFace -> E2E Model Manager")
    print("  Open: http://localhost:7860")
    print("=" * 60)
    uvicorn.run(app, host="127.0.0.1", port=7860)
