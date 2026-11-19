"""Standard response envelope for all fleet services."""

from datetime import datetime, timezone
from typing import Any


def fleet_response(
    data: Any,
    source: str,
    cached: bool = False,
    endpoint: str = "",
) -> dict:
    return {
        "data": data,
        "meta": {
            "source": source,
            "cached": cached,
            "endpoint": endpoint,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": "fleet",
        },
    }


def fleet_error(message: str, code: str = "error", status: int = 500) -> dict:
    return {
        "error": {
            "message": message,
            "code": code,
        },
        "meta": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": "fleet",
        },
    }
