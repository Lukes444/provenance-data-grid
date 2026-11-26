"""Upstream fetchers for prediction markets. Polymarket Gamma API is public."""

import json

from core.http_client import get_client

# Polymarket Gamma API (public, no key for market data)
POLYMARKET_GAMMA = "https://gamma-api.polymarket.com"


async def search_polymarket(query: str, limit: int = 10) -> list[dict]:
    client = await get_client()

    resp = await client.get(
        f"{POLYMARKET_GAMMA}/markets",
        params={
            "limit": 200,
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
            raw_outcomes = m.get("outcomes", "[]")
            raw_prices = m.get("outcomePrices", "[]")
            outcome_texts = json.loads(raw_outcomes) if isinstance(raw_outcomes, str) else raw_outcomes
            outcome_prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices
            outcomes = [
                {"outcome": text, "price": price}
                for text, price in zip(outcome_texts, outcome_prices)
            ]

            results.append({
                "platform": "polymarket",
                "market_id": str(m.get("id")),
                "question": question,
                "volume_usd": m.get("volume"),
                "liquidity_usd": m.get("liquidity"),
                "outcomes": outcomes,
                "end_date": m.get("endDateIso"),
            })

            if len(results) >= limit:
                break

    return results


async def get_polymarket_quote(market_id: str) -> dict | None:
    client = await get_client()

    resp = await client.get(f"{POLYMARKET_GAMMA}/markets/{market_id}")
    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    m = resp.json()
    raw_outcomes = m.get("outcomes", "[]")
    raw_prices = m.get("outcomePrices", "[]")
    outcome_texts = json.loads(raw_outcomes) if isinstance(raw_outcomes, str) else raw_outcomes
    outcome_prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices
    outcomes = [
        {"outcome": text, "price": price}
        for text, price in zip(outcome_texts, outcome_prices)
    ]

    return {
        "platform": "polymarket",
        "market_id": str(m.get("id")),
        "question": m.get("question"),
        "volume_usd": m.get("volume"),
        "liquidity_usd": m.get("liquidity"),
        "outcomes": outcomes,
        "end_date": m.get("endDateIso"),
        "active": m.get("active"),
    }


async def search_kalshi(query: str, limit: int = 10) -> list[dict]:
    """Search Kalshi markets. Requires API key."""
    # TODO: Implement when Kalshi API key is available
    return []
