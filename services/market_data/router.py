"""Market data service: crypto prices, weather, news. All free upstream sources."""

from fastapi import APIRouter, HTTPException

from core.config import get_cache_ttl
from core.cache import cached_get, cached_set
from core.response import fleet_response, fleet_error
from fastapi import Query

from services.market_data.upstream import (
    fetch_crypto_price,
    fetch_weather,
    fetch_stock_quote,
    fetch_crypto_list,
)
from services.market_data.weather_gov import fetch_weather_gov
from services.market_data.news import fetch_google_news, fetch_gdelt_trending
from services.market_data.verified_prices import get_verified_crypto_price
from core.signing import sign_response
from core.fallback import (
    store_good_response, get_stale_response, fleet_response_with_fallback,
    mark_upstream_ok, mark_upstream_failed,
)

router = APIRouter(tags=["market_data"])


@router.get("/price/crypto/{symbol}", summary="Crypto price — USD price, 24h change, volume, market cap")
async def crypto_price(symbol: str):
    """Get current price, 24h change, volume, and market cap for a cryptocurrency. Supports BTC, ETH, SOL, and 100+ coins."""
    symbol = symbol.lower()
    ttl = get_cache_ttl("market_data", "crypto")
    cache_key = symbol

    # Level 1: fresh cache
    cached = cached_get("market_data", "crypto", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="coingecko", cached=True, endpoint="/price/crypto")

    # Level 2: try upstream
    try:
        data = await fetch_crypto_price(symbol)
        if data is None:
            raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found")
        mark_upstream_ok("coingecko")
        cached_set("market_data", "crypto", ttl, cache_key, data)
        store_good_response("/price/crypto", cache_key, data)
        return fleet_response(data, source="coingecko", endpoint="/price/crypto")
    except HTTPException:
        raise
    except Exception as e:
        mark_upstream_failed("coingecko", str(e))

        # Level 3: stale cache fallback (up to 1 hour old)
        stale = get_stale_response("/price/crypto", cache_key, max_age_seconds=3600)
        if stale:
            data, age = stale
            return fleet_response_with_fallback(
                data, source="coingecko", endpoint="/price/crypto",
                cache_key=cache_key, stale=True, stale_age=age,
            )

        raise HTTPException(status_code=502, detail=f"Upstream error: {e}")


@router.get("/weather/{coordinates}", summary="Weather — current conditions and 48h forecast for any coordinates")
async def weather(coordinates: str):
    """Get weather for lat,lon coordinates. Example: /weather/42.36,-71.06"""
    try:
        lat, lon = coordinates.split(",")
        lat, lon = float(lat.strip()), float(lon.strip())
    except (ValueError, IndexError):
        raise HTTPException(status_code=400, detail="Format: /weather/LAT,LON (e.g., /weather/42.36,-71.06)")

    ttl = get_cache_ttl("market_data", "weather")
    cache_key = f"{lat:.2f},{lon:.2f}"

    cached = cached_get("market_data", "weather", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="open-meteo", cached=True, endpoint="/weather")

    try:
        data = await fetch_weather(lat, lon)
        mark_upstream_ok("open-meteo")
        cached_set("market_data", "weather", ttl, cache_key, data)
        store_good_response("/weather", cache_key, data)
        return fleet_response(data, source="open-meteo", endpoint="/weather")
    except Exception as e:
        mark_upstream_failed("open-meteo", str(e))
        stale = get_stale_response("/weather", cache_key, max_age_seconds=7200)
        if stale:
            data, age = stale
            return fleet_response_with_fallback(
                data, source="open-meteo", endpoint="/weather",
                cache_key=cache_key, stale=True, stale_age=age,
            )
        raise HTTPException(status_code=502, detail=f"Upstream error: {e}")


@router.get("/price/stock/{ticker}", summary="Stock quote — price, day range, volume for any US-listed ticker")
async def stock_price(ticker: str):
    """Get current stock quote: price, day high/low, volume, previous close. All US-listed tickers."""
    ticker = ticker.upper()
    ttl = get_cache_ttl("market_data", "stock")
    cache_key = ticker

    cached = cached_get("market_data", "stock", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="yahoo-finance", cached=True, endpoint="/price/stock")

    try:
        data = await fetch_stock_quote(ticker)
        if data is None:
            raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found")
        mark_upstream_ok("yahoo-finance")
        cached_set("market_data", "stock", ttl, cache_key, data)
        store_good_response("/price/stock", cache_key, data)
        return fleet_response(data, source="yahoo-finance", endpoint="/price/stock")
    except HTTPException:
        raise
    except Exception as e:
        mark_upstream_failed("yahoo-finance", str(e))
        stale = get_stale_response("/price/stock", cache_key, max_age_seconds=3600)
        if stale:
            data, age = stale
            return fleet_response_with_fallback(
                data, source="yahoo-finance", endpoint="/price/stock",
                cache_key=cache_key, stale=True, stale_age=age,
            )
        raise HTTPException(status_code=502, detail=f"Upstream error: {e}")


@router.get("/weather-us/{coordinates}", summary="US weather (NWS) — Weather.gov current conditions + 7-day forecast")
async def weather_us(coordinates: str):
    """Get US weather from Weather.gov (NWS). Higher quality than Open-Meteo for US locations.
    Includes current conditions from nearest station + 7-day forecast.
    Example: /weather-us/42.36,-71.06"""
    try:
        lat, lon = coordinates.split(",")
        lat, lon = float(lat.strip()), float(lon.strip())
    except (ValueError, IndexError):
        raise HTTPException(status_code=400, detail="Format: /weather-us/LAT,LON")

    ttl = get_cache_ttl("market_data", "weather")
    cache_key = f"us:{lat:.2f},{lon:.2f}"

    cached = cached_get("market_data", "weather_us", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="weather.gov", cached=True, endpoint="/weather-us")

    try:
        data = await fetch_weather_gov(lat, lon)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Weather.gov error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail="Location outside US coverage")

    cached_set("market_data", "weather_us", ttl, cache_key, data)
    return fleet_response(data, source="weather.gov", endpoint="/weather-us")


@router.get("/price/crypto", summary="Top cryptocurrencies — ranked by market cap with prices and 24h changes")
async def crypto_list(
    limit: int = Query(20, ge=1, le=100, description="Number of coins to return"),
):
    """Get top cryptocurrencies by market cap with prices."""
    ttl = get_cache_ttl("market_data", "crypto")
    cache_key = f"list:{limit}"

    cached = cached_get("market_data", "crypto_list", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="coingecko", cached=True, endpoint="/price/crypto")

    try:
        data = await fetch_crypto_list(limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Upstream error: {e}")

    cached_set("market_data", "crypto_list", ttl, cache_key, data)
    return fleet_response(data, source="coingecko", endpoint="/price/crypto")


@router.get("/news/search", summary="News search — headlines by keyword from Google News")
async def news_search(
    q: str = Query(..., description="Search query for news"),
    limit: int = Query(10, ge=1, le=25),
):
    """Search news headlines via Google News RSS. Free, no API key."""
    ttl = get_cache_ttl("market_data", "news")
    cache_key = f"news:{q.lower()}"

    cached = cached_get("market_data", "news_search", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="google-news", cached=True, endpoint="/news/search")

    try:
        data = await fetch_google_news(query=q, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"News error: {e}")

    cached_set("market_data", "news_search", ttl, cache_key, data)
    return fleet_response(data, source="google-news", endpoint="/news/search")


@router.get("/news/headlines", summary="News headlines — top stories by topic (business, tech, health, sports)")
async def news_headlines(
    topic: str = Query("BUSINESS", description="Topic: WORLD, NATION, BUSINESS, TECHNOLOGY, SCIENCE, HEALTH, SPORTS, ENTERTAINMENT"),
    limit: int = Query(10, ge=1, le=25),
):
    """Get top news headlines by topic. Free, no API key."""
    ttl = get_cache_ttl("market_data", "news")
    cache_key = f"headlines:{topic.upper()}"

    cached = cached_get("market_data", "news_headlines", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="google-news", cached=True, endpoint="/news/headlines")

    try:
        data = await fetch_google_news(topic=topic.upper(), limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"News error: {e}")

    cached_set("market_data", "news_headlines", ttl, cache_key, data)
    return fleet_response(data, source="google-news", endpoint="/news/headlines")


@router.get("/news/trending", include_in_schema=False)
async def news_trending(
    limit: int = Query(10, ge=1, le=25),
):
    """Get globally trending news from GDELT. Free, no API key.

    Returns the most discussed events worldwide in the last 24 hours
    with tone/sentiment analysis.
    """
    ttl = get_cache_ttl("market_data", "news")
    cache_key = f"trending:{limit}"

    cached = cached_get("market_data", "trending", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="gdelt", cached=True, endpoint="/news/trending")

    try:
        data = await fetch_gdelt_trending(limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"GDELT error: {e}")

    cached_set("market_data", "trending", ttl, cache_key, data)
    return fleet_response(data, source="gdelt", endpoint="/news/trending")


@router.get("/price/verified/crypto/{symbol}", summary="Verified crypto price — 3-source consensus with Ed25519 attestation")
async def verified_crypto_price(symbol: str):
    """Multi-source verified crypto price. Queries 3 independent sources
    (CoinGecko, CoinCap, CryptoCompare), checks consensus within 0.5%,
    and returns a signed attestation.

    The response includes each source's value, deviation from median,
    and a consensus flag. Signed with Fleet's Ed25519 key.

    Use /signing/public-key to get the verification key.
    """
    symbol = symbol.lower()
    ttl = get_cache_ttl("market_data", "crypto")
    cache_key = f"verified:{symbol}"

    cached = cached_get("market_data", "verified_crypto", ttl, cache_key)
    if cached is not None:
        return cached  # Already signed

    try:
        data = await get_verified_crypto_price(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Verification error: {e}")

    response = fleet_response(data, source="multi-source-verified", endpoint="/price/verified/crypto")
    signed = sign_response(response, attestation_type="verified")

    cached_set("market_data", "verified_crypto", ttl, cache_key, signed)
    return signed
