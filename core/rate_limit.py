"""Simple in-memory rate limiter. Per-IP and per-endpoint."""

import time
from collections import defaultdict
from threading import Lock

# Sliding window counters
_windows: dict[str, list[float]] = defaultdict(list)
_lock = Lock()

# Default limits
DEFAULT_PER_MINUTE = 60     # per IP per endpoint
DEFAULT_GLOBAL_PER_MINUTE = 600  # per endpoint across all IPs


def check_rate_limit(
    key: str,
    per_minute: int = DEFAULT_PER_MINUTE,
    window_seconds: int = 60,
) -> tuple[bool, int]:
    """Check if a request is within rate limits.

    Returns (allowed: bool, remaining: int).
    """
    now = time.time()
    cutoff = now - window_seconds

    with _lock:
        # Clean old entries
        _windows[key] = [t for t in _windows[key] if t > cutoff]

        if len(_windows[key]) >= per_minute:
            return False, 0

        _windows[key].append(now)
        remaining = per_minute - len(_windows[key])
        return True, remaining


def get_rate_limit_key(client_ip: str, endpoint: str) -> str:
    """Generate a rate limit key from IP and endpoint."""
    return f"{client_ip}:{endpoint}"
