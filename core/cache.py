"""Per-endpoint TTL cache. Wraps cachetools for simple use across services."""

from cachetools import TTLCache
from typing import Any

# Service -> endpoint -> TTLCache
_caches: dict[str, dict[str, TTLCache]] = {}

DEFAULT_MAXSIZE = 4096


def get_cache(service: str, endpoint: str, ttl: int, maxsize: int = DEFAULT_MAXSIZE) -> TTLCache:
    if service not in _caches:
        _caches[service] = {}
    if endpoint not in _caches[service]:
        _caches[service][endpoint] = TTLCache(maxsize=maxsize, ttl=ttl)
    return _caches[service][endpoint]


def _scoped(key: str) -> str:
    """Results filtered by the declared subject (core/screen_context) must never be served to another subject."""
    from core.screen_context import subject
    s = subject()
    return f"{key}|subject={s}" if s else key


def cached_get(service: str, endpoint: str, ttl: int, key: str) -> Any | None:
    cache = get_cache(service, endpoint, ttl)
    return cache.get(_scoped(key))


def cached_set(service: str, endpoint: str, ttl: int, key: str, value: Any) -> None:
    cache = get_cache(service, endpoint, ttl)
    cache[_scoped(key)] = value


def cache_stats() -> dict:
    stats = {}
    for service, endpoints in _caches.items():
        for endpoint, cache in endpoints.items():
            stats[f"{service}/{endpoint}"] = {
                "size": len(cache),
                "maxsize": cache.maxsize,
                "ttl": cache.ttl,
            }
    return stats
