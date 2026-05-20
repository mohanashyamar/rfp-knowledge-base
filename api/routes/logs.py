"""
api/routes/logs.py
------------------
GET /api/logs/stream — Server-Sent Events (SSE) live log stream.

On connect:
  1. Backfills the last 100 buffered log entries.
  2. Streams every new log entry in real time.
  3. Sends a "heartbeat" comment every 15 s to keep proxies alive.

Each SSE event is a JSON object:
  { "time": "HH:MM:SS", "level": "INFO|WARNING|ERROR|DEBUG",
    "module": "<python module>", "message": "..." }

The connection is cleaned up automatically when the client disconnects.
"""

from __future__ import annotations

import asyncio
import json
import queue

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from core.logger import add_subscriber, log_buffer, remove_subscriber

router = APIRouter(prefix="/api/logs", tags=["logs"])

_HEARTBEAT_INTERVAL = 15.0   # seconds between keep-alive SSE comments
_QUEUE_MAXSIZE      = 200    # per-client buffer; slow clients are dropped


def _blocking_get(q: queue.Queue, timeout: float = _HEARTBEAT_INTERVAL):
    """Blocking queue.get wrapped for run_in_executor."""
    try:
        return q.get(timeout=timeout)
    except queue.Empty:
        return None


@router.get("/stream")
async def stream_logs(request: Request):
    """
    SSE endpoint — connect once and receive all backend log lines in real time.
    The browser's EventSource API reconnects automatically on drop.
    """
    q: queue.Queue = queue.Queue(maxsize=_QUEUE_MAXSIZE)
    add_subscriber(q)

    async def generator():
        try:
            # ── Backfill: replay the last 100 stored entries ───────────────
            for entry in list(log_buffer)[-100:]:
                yield f"data: {json.dumps(entry)}\n\n"

            # ── Live stream ────────────────────────────────────────────────
            loop = asyncio.get_event_loop()
            while True:
                if await request.is_disconnected():
                    break
                entry = await loop.run_in_executor(None, _blocking_get, q)
                if entry is None:
                    # No new log within heartbeat window — send keep-alive
                    yield ": heartbeat\n\n"
                else:
                    yield f"data: {json.dumps(entry)}\n\n"
        finally:
            remove_subscriber(q)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",       # disable nginx response buffering
            "Connection":       "keep-alive",
        },
    )
