"""Free tier: FREE_CALLS_PER_DAY calls per IP per day, across all paid endpoints.

After the free calls, requests get HTTP 402 with the price (x402) and the
API-key options. Changed from 100/day per endpoint group to 10/day total
on Dec 24, 2026 (Mike approved) so that agents actually reach a price.
"""

import time
from threading import Lock

FREE_CALLS_PER_DAY = 10

_usage: dict[str, int] = {}
_current_day: int = 0
_lock = Lock()


def _get_day() -> int:
    return int(time.time() // 86400)


def _roll_day() -> None:
    global _current_day
    today = _get_day()
    if today != _current_day:
        _usage.clear()
        _current_day = today


def check_free_tier(client_ip: str, path: str) -> tuple[bool, int]:
    """Check if request qualifies for free tier.
    Returns (allowed, remaining_after_this_call). `path` is unused (kept for callers).
    """
    with _lock:
        _roll_day()
        used = _usage.get(client_ip, 0)
        if used >= FREE_CALLS_PER_DAY:
            return False, 0
        _usage[client_ip] = used + 1
        return True, FREE_CALLS_PER_DAY - used - 1


def get_free_remaining(client_ip: str, path: str = "") -> int:
    with _lock:
        _roll_day()
        return max(0, FREE_CALLS_PER_DAY - _usage.get(client_ip, 0))


def get_total_ip_calls(client_ip: str) -> int:
    """Free-tier calls from this IP today."""
    with _lock:
        return _usage.get(client_ip, 0)
