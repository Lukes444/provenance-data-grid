"""Upstream fetchers for prediction markets. Polymarket Gamma API is public."""

from core.http_client import get_client

# Polymarket Gamma API (public, no key for market data)
POLYMARKET_GAMMA = "https://gamma-api.polymarket.com"


async def search_polymarket(query: str, limit: int = 10) -> list[dict]:
    client = await get_client()

    resp = await client.get(
        f"{POLYMARKET_GAMMA}/markets",
        params={
            "limit": limit,
            "active": "true",
            "closed": "false",
        },
    )
    resp.raise_for_status()
    markets = resp.json()

    # Filter by query (gamma API doesn't have text search, so we filter client-side)
    query_lower = query.lower()
    results = []

    for m in markets:
        question = m.get("question", "")
        description = m.get("description", "")

        if query_lower in question.lower() or query_lower in description.lower():
            tokens = m.get("tokens", [])
            outcomes = []
            for t in tokens:
                outcomes.append({
                    "outcome": t.get("outcome"),
                    "token_id": t.get("token_id"),
                    "price": t.get("price"),
                })

            results.append({
                "platform": "polymarket",
                "market_id": m.get("condition_id"),
                "question": question,
                "volume_usd": m.get("volume"),
                "liquidity_usd": m.get("liquidity"),
                "outcomes": outcomes,
                "end_date": m.get("end_date_iso"),
            })

            if len(results) >= limit:
                break

    return results


async def get_polymarket_quote(condition_id: str) -> dict | None:
    client = await get_client()

    resp = await client.get(f"{POLYMARKET_GAMMA}/markets/{condition_id}")
    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    m = resp.json()
    tokens = m.get("tokens", [])
    outcomes = []
    for t in tokens:
        outcomes.append({
            "outcome": t.get("outcome"),
            "token_id": t.get("token_id"),
            "price": t.get("price"),
        })

    return {
        "platform": "polymarket",
        "market_id": condition_id,
        "question": m.get("question"),
        "volume_usd": m.get("volume"),
        "liquidity_usd": m.get("liquidity"),
        "outcomes": outcomes,
        "end_date": m.get("end_date_iso"),
        "active": m.get("active"),
    }


async def search_kalshi(query: str, limit: int = 10) -> list[dict]:
    """Search Kalshi markets. Requires API key."""
    # TODO: Implement when Kalshi API key is available
    return []
