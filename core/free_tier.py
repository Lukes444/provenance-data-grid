"""Free tier: 100 calls per IP per endpoint group per day."""

import time
from threading import Lock

FREE_CALLS_PER_DAY = 100

_usage: dict[str, int] = {}
_current_day: int = 0
_lock = Lock()


def _get_day() -> int:
    return int(time.time() // 86400)


def _endpoint_group(path: str) -> str:
    """Group endpoints so /price/crypto/btc and /price/crypto/eth share a quota."""
    parts = path.strip("/").split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else parts[0]


def check_free_tier(client_ip: str, path: str) -> tuple[bool, int]:
    """Check if request qualifies for free tier.
    Returns (allowed, remaining_after_this_call).
    """
    global _current_day, _usage

    today = _get_day()
    group = _endpoint_group(path)
    key = f"{client_ip}:{group}"

    with _lock:
        if today != _current_day:
            _usage.clear()
            _current_day = today

        used = _usage.get(key, 0)
        if used >= FREE_CALLS_PER_DAY:
            return False, 0

        _usage[key] = used + 1
        return True, FREE_CALLS_PER_DAY - used - 1


def get_free_remaining(client_ip: str, path: str) -> int:
    today = _get_day()
    group = _endpoint_group(path)
    key = f"{client_ip}:{group}"

    with _lock:
        if today != _current_day:
            return FREE_CALLS_PER_DAY
        return max(0, FREE_CALLS_PER_DAY - _usage.get(key, 0))


def get_total_ip_calls(client_ip: str) -> int:
    """Total calls from this IP across all endpoint groups today."""
    prefix = f"{client_ip}:"
    with _lock:
        return sum(v for k, v in _usage.items() if k.startswith(prefix))
