"""Shared async HTTP client with sensible defaults."""

import httpx

_client: httpx.AsyncClient | None = None

DEFAULT_TIMEOUT = httpx.Timeout(
    connect=10.0,
    read=15.0,
    write=5.0,
    pool=10.0,
)

DEFAULT_HEADERS = {
    "User-Agent": "Fleet/1.0 (data-service; +https://fleet.neprovenance.com)",
    "Accept": "application/json",
}


async def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=DEFAULT_TIMEOUT,
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
            ),
        )
    return _client


async def close_client():
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
        _client = None
