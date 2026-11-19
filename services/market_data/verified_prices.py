"""Multi-source price verification. Queries 3 independent sources,
checks consensus, and returns a signed attestation.

This is the difference between "CoinGecko says $62,000" and
"3 independent sources agree BTC is $62,000 ± 0.1%."

Sources (all free, no keys, tested Nov 2026):
- CoinGecko: REST API, largest crypto data aggregator
- Coinbase: Public spot price API
- Kraken: Public ticker API
"""

import asyncio
from core.http_client import get_client
from core.signing import assess_consensus

# Kraken uses different pair names
KRAKEN_PAIRS = {
    "btc": "XBTUSD", "eth": "ETHUSD", "sol": "SOLUSD",
    "xrp": "XRPUSD", "ada": "ADAUSD", "doge": "DOGEUSD",
    "dot": "DOTUSD", "link": "LINKUSD", "avax": "AVAXUSD",
    "usdc": "USDCUSD", "usdt": "USDTUSD",
}

# Coinbase uses standard format
COINBASE_PAIRS = {
    "btc": "BTC-USD", "eth": "ETH-USD", "sol": "SOL-USD",
    "bnb": "BNB-USD", "xrp": "XRP-USD", "ada": "ADA-USD",
    "doge": "DOGE-USD", "dot": "DOT-USD", "avax": "AVAX-USD",
    "link": "LINK-USD", "uni": "UNI-USD", "usdc": "USDC-USD",
    "usdt": "USDT-USD",
}


async def fetch_coingecko_price(symbol: str) -> float | None:
    """CoinGecko — Source 1."""
    from services.market_data.upstream import SYMBOL_MAP, COINGECKO_BASE
    client = await get_client()
    coin_id = SYMBOL_MAP.get(symbol, symbol)

    try:
        resp = await client.get(
            f"{COINGECKO_BASE}/simple/price",
            params={"ids": coin_id, "vs_currencies": "usd"},
        )
        resp.raise_for_status()
        return resp.json().get(coin_id, {}).get("usd")
    except Exception:
        return None


async def fetch_coinbase_price(symbol: str) -> float | None:
    """Coinbase public spot price — Source 2."""
    client = await get_client()
    pair = COINBASE_PAIRS.get(symbol, f"{symbol.upper()}-USD")

    try:
        resp = await client.get(f"https://api.coinbase.com/v2/prices/{pair}/spot")
        resp.raise_for_status()
        amount = resp.json().get("data", {}).get("amount")
        return float(amount) if amount else None
    except Exception:
        return None


async def fetch_kraken_price(symbol: str) -> float | None:
    """Kraken public ticker — Source 3."""
    client = await get_client()
    pair = KRAKEN_PAIRS.get(symbol)
    if not pair:
        return None

    try:
        resp = await client.get(
            "https://api.kraken.com/0/public/Ticker",
            params={"pair": pair},
        )
        resp.raise_for_status()
        result = resp.json().get("result", {})
        if not result:
            return None
        # Kraken returns data keyed by pair name (sometimes different from input)
        data = list(result.values())[0]
        # "c" = last trade close price [price, lot_volume]
        return float(data["c"][0])
    except Exception:
        return None


async def get_verified_crypto_price(symbol: str) -> dict:
    """Query 3 independent sources and return consensus-verified price."""
    results = await asyncio.gather(
        fetch_coingecko_price(symbol),
        fetch_coinbase_price(symbol),
        fetch_kraken_price(symbol),
        return_exceptions=True,
    )

    source_values = []
    source_names = ["coingecko", "coinbase", "kraken"]

    for name, result in zip(source_names, results):
        if isinstance(result, Exception) or result is None:
            source_values.append((name, None))
        else:
            source_values.append((name, result))

    consensus = assess_consensus(source_values, tolerance_pct=0.5)

    return {
        "symbol": symbol,
        "verified_price": consensus.get("median") if consensus.get("consensus") else None,
        "consensus": consensus,
    }
