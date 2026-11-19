"""Upstream data fetchers for market data service. All free, no keys needed."""

from core.http_client import get_client


# --- CoinGecko (free, no key) ---

COINGECKO_BASE = "https://api.coingecko.com/api/v3"

# Map common symbols to CoinGecko IDs
SYMBOL_MAP = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "usdc": "usd-coin",
    "usdt": "tether",
    "sol": "solana",
    "bnb": "binancecoin",
    "xrp": "ripple",
    "ada": "cardano",
    "doge": "dogecoin",
    "dot": "polkadot",
    "avax": "avalanche-2",
    "matic": "matic-network",
    "link": "chainlink",
    "uni": "uniswap",
    "arb": "arbitrum",
    "op": "optimism",
    "base": "base-protocol",
}


async def fetch_crypto_price(symbol: str) -> dict | None:
    coin_id = SYMBOL_MAP.get(symbol, symbol)
    client = await get_client()

    resp = await client.get(
        f"{COINGECKO_BASE}/simple/price",
        params={
            "ids": coin_id,
            "vs_currencies": "usd",
            "include_24hr_change": "true",
            "include_24hr_vol": "true",
            "include_market_cap": "true",
        },
    )
    resp.raise_for_status()
    data = resp.json()

    if coin_id not in data:
        return None

    d = data[coin_id]
    return {
        "symbol": symbol,
        "coin_id": coin_id,
        "price_usd": d.get("usd"),
        "change_24h_pct": d.get("usd_24h_change"),
        "volume_24h_usd": d.get("usd_24h_vol"),
        "market_cap_usd": d.get("usd_market_cap"),
    }


# --- Open-Meteo (free, no key) ---

OPEN_METEO_BASE = "https://api.open-meteo.com/v1"


async def fetch_weather(lat: float, lon: float) -> dict:
    client = await get_client()

    resp = await client.get(
        f"{OPEN_METEO_BASE}/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,wind_direction_10m",
            "hourly": "temperature_2m,precipitation_probability,weather_code",
            "forecast_hours": 48,
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "auto",
        },
    )
    resp.raise_for_status()
    data = resp.json()

    current = data.get("current", {})
    hourly = data.get("hourly", {})

    return {
        "coordinates": {"lat": lat, "lon": lon},
        "timezone": data.get("timezone"),
        "current": {
            "temperature_f": current.get("temperature_2m"),
            "apparent_temperature_f": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "precipitation_in": current.get("precipitation"),
            "weather_code": current.get("weather_code"),
            "wind_speed_mph": current.get("wind_speed_10m"),
            "wind_direction_deg": current.get("wind_direction_10m"),
        },
        "forecast_48h": {
            "times": hourly.get("time", []),
            "temperatures_f": hourly.get("temperature_2m", []),
            "precip_probability_pct": hourly.get("precipitation_probability", []),
            "weather_codes": hourly.get("weather_code", []),
        },
    }


# --- Yahoo Finance (free, unofficial) ---

async def fetch_crypto_list(limit: int = 20) -> dict:
    """Get top cryptocurrencies by market cap."""
    client = await get_client()

    resp = await client.get(
        f"{COINGECKO_BASE}/coins/markets",
        params={
            "vs_currency": "usd",
            "order": "market_cap_desc",
            "per_page": limit,
            "page": 1,
            "sparkline": "false",
            "price_change_percentage": "24h",
        },
    )
    resp.raise_for_status()
    coins = resp.json()

    return {
        "count": len(coins),
        "coins": [
            {
                "symbol": c.get("symbol"),
                "name": c.get("name"),
                "price_usd": c.get("current_price"),
                "market_cap_usd": c.get("market_cap"),
                "volume_24h_usd": c.get("total_volume"),
                "change_24h_pct": c.get("price_change_percentage_24h"),
                "rank": c.get("market_cap_rank"),
            }
            for c in coins
        ],
    }


# --- Yahoo Finance (free, unofficial) ---

YAHOO_QUOTE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"


async def fetch_stock_quote(ticker: str) -> dict | None:
    client = await get_client()

    resp = await client.get(
        YAHOO_QUOTE_URL.format(ticker=ticker),
        params={"interval": "1d", "range": "1d"},
        headers={"User-Agent": "Mozilla/5.0"},
    )

    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    data = resp.json()
    result = data.get("chart", {}).get("result")
    if not result:
        return None

    meta = result[0].get("meta", {})
    return {
        "ticker": ticker,
        "price": meta.get("regularMarketPrice"),
        "previous_close": meta.get("chartPreviousClose"),
        "currency": meta.get("currency"),
        "exchange": meta.get("exchangeName"),
        "market_state": meta.get("marketState"),
        "day_high": meta.get("regularMarketDayHigh"),
        "day_low": meta.get("regularMarketDayLow"),
        "volume": meta.get("regularMarketVolume"),
    }
