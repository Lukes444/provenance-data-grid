"""Prediction markets service: Kalshi + Polymarket data with builder code attribution."""

from fastapi import APIRouter, HTTPException, Query

from core.config import get_cache_ttl, settings
from core.cache import cached_get, cached_set
from core.response import fleet_response

router = APIRouter(tags=["prediction_markets"])


@router.get("/market/search", summary="Prediction market search — find markets on Polymarket and Kalshi")
async def market_search(
    q: str = Query(..., description="Search query for prediction markets"),
):
    """Search prediction markets across Kalshi and Polymarket."""
    ttl = get_cache_ttl("prediction_markets", "search")
    cache_key = q.lower().strip()

    cached = cached_get("prediction_markets", "search", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="multi", cached=True, endpoint="/market/search")

    results = []

    # Polymarket (uses public gamma API, no key needed for search)
    try:
        from services.prediction_markets.upstream import search_polymarket
        pm_results = await search_polymarket(q)
        results.extend(pm_results)
    except Exception:
        pass

    # Kalshi (needs API key)
    if settings.kalshi_api_key:
        try:
            from services.prediction_markets.upstream import search_kalshi
            k_results = await search_kalshi(q)
            results.extend(k_results)
        except Exception:
            pass

    data = {
        "query": q,
        "result_count": len(results),
        "results": results,
    }

    cached_set("prediction_markets", "search", ttl, cache_key, data)
    return fleet_response(data, source="multi", endpoint="/market/search")


@router.get("/market/quote/{market_id}", summary="Prediction market quote — bid/ask/last price and volume")
async def market_quote(market_id: str):
    """Get current best bid/ask/last for a market."""
    # Validate market_id: must be numeric (Polymarket) or alphanumeric (Kalshi)
    if not market_id.isalnum() or len(market_id) > 128:
        raise HTTPException(status_code=400, detail=f"Invalid market_id: {market_id!r}")

    ttl = get_cache_ttl("prediction_markets", "quote")
    cache_key = market_id

    cached = cached_get("prediction_markets", "quote", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="polymarket", cached=True, endpoint="/market/quote")

    try:
        from services.prediction_markets.upstream import get_polymarket_quote
        data = await get_polymarket_quote(market_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Quote error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail=f"Market not found: {market_id}")

    cached_set("prediction_markets", "quote", ttl, cache_key, data)
    return fleet_response(data, source="polymarket", endpoint="/market/quote")
