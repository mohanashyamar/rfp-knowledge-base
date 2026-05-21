"""
core/logger.py
--------------
Centralized logging for the RFP Knowledge Base.

Provides:
  1. Rich terminal output (stderr).
  2. Rotating file logging (logs/app.log).
  3. In-memory ring buffer + subscriber queues for SSE live streaming.

MCP servers must keep stdout reserved for JSON-RPC protocol messages, so the
console handler intentionally writes to stderr.
"""

import collections
import logging
import os
import queue as _queue
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler

from rich.console import Console
from rich.logging import RichHandler

from core import config

# ── File setup ─────────────────────────────────────────────────────────────────
LOG_DIR = config.LOG_DIR
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "app.log"

# ── In-memory ring buffer (SSE / UI log panel) ─────────────────────────────────
# Holds the last 500 structured log entries available to any SSE subscriber.
log_buffer: collections.deque = collections.deque(maxlen=500)

_subscribers: list[_queue.Queue] = []
_subscribers_lock = threading.Lock()


def add_subscriber(q: _queue.Queue) -> None:
    """Register a per-connection queue to receive new log entries."""
    with _subscribers_lock:
        _subscribers.append(q)


def remove_subscriber(q: _queue.Queue) -> None:
    """Deregister a queue (called when the SSE client disconnects)."""
    with _subscribers_lock:
        try:
            _subscribers.remove(q)
        except ValueError:
            pass


class InMemoryLogHandler(logging.Handler):
    """
    Appends every log record to the ring buffer and fans it out to all
    currently connected SSE subscribers.  Subscribers whose queues are
    full (slow clients) are silently dropped to avoid back-pressure.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = {
                "time":    datetime.now().strftime("%H:%M:%S"),
                "level":   record.levelname,
                "module":  record.module,
                "message": record.getMessage(),
            }
            log_buffer.append(entry)
            with _subscribers_lock:
                dead: list[_queue.Queue] = []
                for q in _subscribers:
                    try:
                        q.put_nowait(entry)
                    except _queue.Full:
                        dead.append(q)
                for q in dead:
                    _subscribers.remove(q)
        except Exception:  # noqa: BLE001 — logging.Handler.emit() contract requires broad catch
            self.handleError(record)


# ── Logger instance ────────────────────────────────────────────────────────────
log = logging.getLogger("rfp_system")
log.setLevel(logging.DEBUG)

if not log.handlers:
    # 1. Rich console (stderr)
    _console = Console(stderr=True)
    _rich_handler = RichHandler(
        console=_console,
        show_time=True,
        show_path=False,
        markup=True,
    )
    _console_level = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    _rich_handler.setLevel(_console_level)

    # 2. Rotating file (always DEBUG)
    _file_fmt = logging.Formatter(
        fmt="%(asctime)s [%(levelname)-8s] %(name)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    _file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    _file_handler.setFormatter(_file_fmt)
    _file_handler.setLevel(logging.DEBUG)

    # 3. In-memory (INFO and above — keeps the UI panel uncluttered)
    _mem_handler = InMemoryLogHandler()
    _mem_handler.setLevel(logging.DEBUG)

    log.addHandler(_rich_handler)
    log.addHandler(_file_handler)
    log.addHandler(_mem_handler)
    log.propagate = False
