"""Fallback layer: stale cache, graceful degradation, upstream health tracking.

Philosophy: a stale answer is better than an error. An agent that gets a
30-second-old price will come back. An agent that gets a 502 will not.

Three levels of fallback:
1. Fresh cache hit (normal, <TTL)
2. Stale cache hit (upstream failed, return last known good value with stale flag)
3. Static fallback (everything failed, return a minimal useful response)
"""

import time
from typing import Any
from collections import defaultdict
from threading import Lock

# Stale cache: stores last known good response per endpoint+key, no TTL expiry
_stale_cache: dict[str, dict[str, tuple[Any, float]]] = defaultdict(dict)
_stale_lock = Lock()

# Upstream health tracking
_upstream_status: dict[str, dict] = {}
_status_lock = Lock()


def store_good_response(endpoint: str, key: str, data: Any):
    """Store a known-good response for fallback use. Called on every successful upstream fetch."""
    with _stale_lock:
        _stale_cache[endpoint][key] = (data, time.time())
        # Cap stale cache at 10K entries per endpoint
        if len(_stale_cache[endpoint]) > 10_000:
            oldest_key = min(_stale_cache[endpoint], key=lambda k: _stale_cache[endpoint][k][1])
            del _stale_cache[endpoint][oldest_key]


def get_stale_response(endpoint: str, key: str, max_age_seconds: int = 3600) -> tuple[Any, float] | None:
    """Get a stale cached response. Returns (data, age_seconds) or None."""
    with _stale_lock:
        entry = _stale_cache.get(endpoint, {}).get(key)
        if entry is None:
            return None
        data, stored_at = entry
        age = time.time() - stored_at
        if age > max_age_seconds:
            return None
        return data, age


def mark_upstream_ok(source: str):
    """Mark an upstream source as healthy."""
    with _status_lock:
        _upstream_status[source] = {
            "status": "ok",
            "last_ok": time.time(),
            "consecutive_failures": 0,
        }


def mark_upstream_failed(source: str, error: str = ""):
    """Mark an upstream source as failing."""
    with _status_lock:
        current = _upstream_status.get(source, {})
        _upstream_status[source] = {
            "status": "degraded",
            "last_error": error,
            "last_error_at": time.time(),
            "last_ok": current.get("last_ok"),
            "consecutive_failures": current.get("consecutive_failures", 0) + 1,
        }


def is_upstream_healthy(source: str) -> bool:
    """Check if an upstream source is healthy."""
    with _status_lock:
        status = _upstream_status.get(source, {})
        return status.get("status") != "degraded" or status.get("consecutive_failures", 0) < 3


def get_upstream_health() -> dict:
    """Get health status of all upstream sources."""
    with _status_lock:
        return dict(_upstream_status)


def fleet_response_with_fallback(
    data: Any,
    source: str,
    endpoint: str,
    cache_key: str,
    stale: bool = False,
    stale_age: float = 0,
) -> dict:
    """Build a response with stale/fallback metadata."""
    from core.response import fleet_response
    resp = fleet_response(data, source=source, endpoint=endpoint)
    if stale:
        resp["meta"]["stale"] = True
        resp["meta"]["stale_age_seconds"] = round(stale_age)
        resp["meta"]["note"] = "Upstream source temporarily unavailable. Returning last known good data."
    return resp
