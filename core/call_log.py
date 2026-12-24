"""Durable per-call log: one JSON line per request, daily files.

Why: in-memory metrics reset on every restart, and fleet.call_log has never
been written, so there was no record of who calls what or where the funnel
breaks. Files live in data/call_logs/ (data/ is excluded from the deploy
rsync, so a deploy cannot delete them).

Privacy (matches /privacy): no query strings, no bodies; the client IP is
stored only as a salted hash; files older than RETENTION_DAYS are deleted.
"""

import hashlib
import json
import os
import queue
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "data" / "call_logs"
RETENTION_DAYS = 90
_SALT = os.getenv("CALL_LOG_SALT", "pdg-call-log")

_q: "queue.Queue[dict]" = queue.Queue(maxsize=50000)
_started = False
_lock = threading.Lock()


def ip_hash(ip: str) -> str:
    return hashlib.sha256((_SALT + (ip or "")).encode()).hexdigest()[:16]


def record(**fields) -> None:
    """Queue one call record; never blocks or raises in the request path."""
    _ensure_started()
    fields.setdefault("ts", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        _q.put_nowait(fields)
    except queue.Full:
        pass


def _ensure_started() -> None:
    global _started
    if _started:
        return
    with _lock:
        if not _started:
            threading.Thread(target=_writer, name="call-log-writer", daemon=True).start()
            _started = True


def _prune() -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).strftime("%Y-%m-%d")
    for f in LOG_DIR.glob("calls-*.jsonl"):
        if f.stem[len("calls-"):] < cutoff:
            try:
                f.unlink()
            except OSError:
                pass


def _writer() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    last_prune = 0.0
    while True:
        batch = [_q.get()]
        try:
            while len(batch) < 500:
                batch.append(_q.get_nowait())
        except queue.Empty:
            pass
        by_day: dict[str, list[str]] = {}
        for rec in batch:
            by_day.setdefault(rec["ts"][:10], []).append(json.dumps(rec, separators=(",", ":")))
        for day, lines in by_day.items():
            try:
                with open(LOG_DIR / f"calls-{day}.jsonl", "a") as fh:
                    fh.write("\n".join(lines) + "\n")
            except OSError:
                pass
        if time.time() - last_prune > 3600:
            _prune()
            last_prune = time.time()
        time.sleep(1)
