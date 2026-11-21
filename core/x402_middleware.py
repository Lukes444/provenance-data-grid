"""x402 payment middleware using the official x402 SDK + Coinbase CDP facilitator.

When CDP key is configured: real x402 payment verification and settlement.
When not configured: dry-run mode (logs what would be charged, serves data free).
"""

import logging

from fastapi import Request
from starlette.responses import JSONResponse, Response

from core.config import settings, get_pricing, load_services_config

logger = logging.getLogger("fleet.x402")

# Endpoints that never require payment
FREE_PATHS = {
    "/", "/health", "/metrics", "/docs", "/openapi.json",
    "/docs/oauth2-redirect", "/redoc", "/favicon.ico",
    "/signing/public-key", "/dashboard", "/llms.txt",
    "/.well-known/x402", "/.well-known/x402.json",
    "/.well-known/agent-card.json", "/robots.txt",
}

# Map URL path prefixes to (service, endpoint) for pricing lookup
def _get_service_and_endpoint(path: str) -> tuple[str, str] | None:
    parts = path.strip("/").split("/")
    if not parts:
        return None

    mapping = {
        "price": ("market_data", "verified_crypto" if len(parts) > 1 and parts[1] == "verified" else (parts[1] if len(parts) > 1 else "crypto")),
        "weather": ("market_data", "weather"),
        "weather-us": ("market_data", "weather"),
        "news": ("market_data", "news"),
        "web": ("web_extract", parts[1] if len(parts) > 1 else "extract"),
        "entity": ("entity_verify", parts[1] if len(parts) > 1 else "search"),
        "address": ("entity_verify", "address_lookup" if len(parts) > 1 and parts[1] == "lookup" else "address_enrich"),
        "provider": ("entity_verify", "provider"),
        "company": ("entity_verify", "officers" if len(parts) > 2 and parts[2] == "financials" else "search"),
        "sanctions": ("entity_verify", "sanctions"),
        "intelligence": ("entity_verify", "intelligence"),
        "chain": ("chain_reads", parts[1] if len(parts) > 1 else "balance"),
        "market": ("prediction_markets", parts[1] if len(parts) > 1 else "search"),
    }

    return mapping.get(parts[0])


def _build_routes_config() -> dict:
    """Build x402 SDK routes config from services.yaml pricing, with Bazaar discovery."""
    from x402.extensions.bazaar import declare_discovery_extension, OutputConfig

    routes = {}

    # Each route: (pattern, service, endpoint, description, discovery_kwargs)
    route_defs = [
        # --- Crypto / Market Data ---
        ("GET /price/crypto/:symbol", "market_data", "crypto",
         "Cryptocurrency price, 24h change, volume, market cap by symbol",
         dict(
             path_params_schema={"properties": {"symbol": {"type": "string", "description": "Crypto symbol e.g. btc, eth, sol"}}, "required": ["symbol"]},
             output={"example": {"symbol": "btc", "price_usd": 97432.10, "change_24h_pct": 2.3, "volume_24h": 48200000000, "market_cap": 1920000000000}},
         )),
        ("GET /price/crypto", "market_data", "crypto",
         "Top cryptocurrencies ranked by market cap",
         dict(
             input={"limit": 20},
             input_schema={"properties": {"limit": {"type": "integer", "description": "Number of coins (default 20, max 100)"}}}
         )),
        ("GET /price/verified/crypto/:symbol", "market_data", "verified_crypto",
         "Multi-source verified crypto price with Ed25519 attestation (3 exchanges)",
         dict(
             path_params_schema={"properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
             output={"example": {"symbol": "btc", "price_usd": 97432.10, "sources": ["coingecko", "coinbase", "kraken"], "confidence": "high", "attestation": {"signature": "...", "timestamp": "..."}}},
         )),
        ("GET /price/stock/:ticker", "market_data", "stock",
         "Stock quote: price, day range, volume, market cap by ticker",
         dict(
             path_params_schema={"properties": {"ticker": {"type": "string", "description": "Stock ticker e.g. AAPL, MSFT"}}, "required": ["ticker"]},
             output={"example": {"ticker": "AAPL", "price": 189.50, "change_pct": 1.2, "volume": 52000000}},
         )),

        # --- Weather ---
        ("GET /weather/:coords", "market_data", "weather",
         "Current weather and 48h forecast for coordinates (worldwide, Open-Meteo)",
         dict(
             path_params_schema={"properties": {"coords": {"type": "string", "description": "lat,lon e.g. 42.36,-71.06"}}, "required": ["coords"]},
             output={"example": {"location": "42.36,-71.06", "temperature_f": 45, "condition": "partly cloudy", "forecast_48h": []}},
         )),
        ("GET /weather-us/:coords", "market_data", "weather",
         "US weather from NWS (Weather.gov) with alerts for coordinates",
         dict(
             path_params_schema={"properties": {"coords": {"type": "string", "description": "lat,lon (US only)"}}, "required": ["coords"]},
             output={"example": {"location": "42.36,-71.06", "temperature_f": 45, "condition": "partly cloudy", "alerts": []}},
         )),

        # --- News ---
        ("GET /news/*", "market_data", "news",
         "News headlines by topic or search, trending stories from Google News and GDELT",
         dict(
             input={"q": "bitcoin", "topic": "technology"},
             input_schema={"properties": {"q": {"type": "string"}, "topic": {"type": "string"}}},
             output={"example": {"articles": [{"title": "...", "source": "...", "url": "...", "published": "..."}]}},
         )),

        # --- Web Extract ---
        ("GET /web/extract", "web_extract", "extract",
         "Extract clean markdown from any URL (article content, no ads/nav)",
         dict(
             input={"url": "https://example.com/article"},
             input_schema={"properties": {"url": {"type": "string", "format": "uri"}}, "required": ["url"]},
             output={"example": {"url": "https://example.com/article", "title": "Article Title", "content_md": "# Article\n\nBody text...", "word_count": 1200}},
         )),
        ("POST /web/extract-batch", "web_extract", "extract_batch",
         "Extract markdown from up to 5 URLs in parallel",
         dict(
             input={"urls": ["https://example.com/1", "https://example.com/2"]},
             input_schema={"properties": {"urls": {"type": "array", "items": {"type": "string", "format": "uri"}, "maxItems": 5}}, "required": ["urls"]},
             body_type="json",
             output={"example": {"results": [{"url": "...", "title": "...", "content_md": "..."}]}},
         )),
        ("GET /web/search", "web_extract", "search",
         "Web search via Brave Search API with structured results",
         dict(
             input={"q": "OFAC sanctions screening API"},
             input_schema={"properties": {"q": {"type": "string"}}, "required": ["q"]},
             output={"example": {"query": "...", "results": [{"title": "...", "url": "...", "snippet": "..."}]}},
         )),

        # --- Entity Verify ---
        ("GET /entity/search", "entity_verify", "search",
         "Search businesses across SEC, NPPES (9.89M providers), and 5 state SOS databases",
         dict(
             input={"name": "Acme Corp", "state": "NY"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}}, "required": ["name"]},
             output={"example": {"results": [{"name": "ACME CORP", "source": "ny_sos", "status": "Active", "formation_date": "2015-03-12"}]}},
         )),
        ("GET /entity/federal", "entity_verify", "federal",
         "Federal contractor/grantee lookup from SAM.gov (876K entities, HUBZone/8(a)/WOSB certs)",
         dict(
             input={"name": "Acme Corp"},
             input_schema={"properties": {"name": {"type": "string"}}, "required": ["name"]},
             output={"example": {"results": [{"legal_name": "ACME CORP", "uei": "...", "status": "Active", "certifications": ["HUBZone"]}]}},
         )),
        ("GET /intelligence/*", "entity_verify", "intelligence",
         "Cross-source entity intelligence with confidence scoring and Ed25519 attestation (premium)",
         dict(
             input={"name": "Acme Corp", "state": "NY"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}}, "required": ["name"]},
             output={"example": {"entity": "ACME CORP", "sources_checked": 6, "confidence": 0.92, "attestation": {"signature": "..."}}},
         )),
        ("GET /sanctions/screen", "entity_verify", "sanctions",
         "OFAC SDN sanctions screening (19,596 entries, fuzzy match)",
         dict(
             input={"name": "John Smith"},
             input_schema={"properties": {"name": {"type": "string"}}, "required": ["name"]},
             output={"example": {"query": "John Smith", "matches": [], "screened_against": "OFAC SDN", "entries_count": 19596}},
         )),
        ("GET /provider/search", "entity_verify", "provider",
         "US healthcare provider search from NPPES (9.89M NPI records)",
         dict(
             input={"name": "smith", "state": "MA"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}, "specialty": {"type": "string"}}, "required": ["name"]},
             output={"example": {"results": [{"npi": "1234567890", "name": "SMITH, JOHN", "specialty": "Internal Medicine", "city": "Boston", "state": "MA"}]}},
         )),
        ("GET /provider/*", "entity_verify", "provider",
         "Healthcare providers at a specific address or by NPI",
         dict(
             input={"address": "123 Main St", "state": "MA"},
             input_schema={"properties": {"address": {"type": "string"}, "state": {"type": "string"}, "npi": {"type": "string"}}},
         )),
        ("GET /address/lookup", "entity_verify", "address_lookup",
         "Property data lookup for New England (CT, MA, ME, NH, RI, VT) via NE Provenance",
         dict(
             input={"address": "123 Main St", "city": "Boston", "state": "MA"},
             input_schema={"properties": {"address": {"type": "string"}, "city": {"type": "string"}, "state": {"type": "string"}}, "required": ["address", "state"]},
             output={"example": {"address": "123 MAIN ST", "city": "BOSTON", "state": "MA", "owner": "...", "use_class": "Residential", "year_built": 1920}},
         )),
        ("GET /address/enrich", "entity_verify", "address_enrich",
         "Multi-source address enrichment (property + providers + entities at address)",
         dict(
             input={"address": "123 Main St", "city": "Boston", "state": "MA"},
             input_schema={"properties": {"address": {"type": "string"}, "city": {"type": "string"}, "state": {"type": "string"}}, "required": ["address", "state"]},
         )),
        ("GET /company/:cik", "entity_verify", "search",
         "SEC company details by CIK number from EDGAR",
         dict(
             path_params_schema={"properties": {"cik": {"type": "string", "description": "SEC CIK number"}}, "required": ["cik"]},
             output={"example": {"cik": "0000320193", "name": "Apple Inc.", "ticker": "AAPL", "sic": "3571", "filings": []}},
         )),
        ("GET /company/:cik/financials", "entity_verify", "officers",
         "SEC company financials (revenue, net income, assets) from EDGAR XBRL",
         dict(
             path_params_schema={"properties": {"cik": {"type": "string"}}, "required": ["cik"]},
             output={"example": {"cik": "0000320193", "name": "Apple Inc.", "revenue": 383000000000, "net_income": 97000000000}},
         )),

        # --- Chain Reads ---
        ("GET /chain/balance/:address", "chain_reads", "balance",
         "ETH + top ERC-20 token balances for any address on Base/Ethereum/Arbitrum",
         dict(
             path_params_schema={"properties": {"address": {"type": "string", "description": "0x wallet address"}}, "required": ["address"]},
             input={"chain": "base"},
             input_schema={"properties": {"chain": {"type": "string", "enum": ["base", "ethereum", "arbitrum"]}}},
             output={"example": {"address": "0x...", "chain": "base", "eth_balance": "1.234", "tokens": []}},
         )),
        ("GET /chain/gas", "chain_reads", "gas",
         "Current gas price, base fee, and priority fee on Base/Ethereum/Arbitrum",
         dict(
             input={"chain": "base"},
             input_schema={"properties": {"chain": {"type": "string", "enum": ["base", "ethereum", "arbitrum"]}}},
             output={"example": {"chain": "base", "gas_price_gwei": 0.001, "base_fee_gwei": 0.0005}},
         )),
        ("GET /chain/tx/:hash", "chain_reads", "tx",
         "Transaction details + receipt + status by hash",
         dict(
             path_params_schema={"properties": {"hash": {"type": "string", "description": "Transaction hash"}}, "required": ["hash"]},
             input={"chain": "base"},
             input_schema={"properties": {"chain": {"type": "string", "enum": ["base", "ethereum", "arbitrum"]}}},
             output={"example": {"hash": "0x...", "status": "success", "from": "0x...", "to": "0x...", "value": "0.1"}},
         )),

        # --- Prediction Markets ---
        ("GET /market/search", "prediction_markets", "search",
         "Search prediction markets across Polymarket and Kalshi by keyword",
         dict(
             input={"q": "presidential election"},
             input_schema={"properties": {"q": {"type": "string"}}, "required": ["q"]},
             output={"example": {"results": [{"title": "...", "platform": "polymarket", "yes_price": 0.65, "volume": 5000000}]}},
         )),
        ("GET /market/quote/:id", "prediction_markets", "quote",
         "Prediction market quote: best bid/ask, last price, volume",
         dict(
             path_params_schema={"properties": {"id": {"type": "string", "description": "Market condition ID"}}, "required": ["id"]},
             output={"example": {"id": "...", "title": "...", "yes_bid": 0.64, "yes_ask": 0.66, "volume_24h": 120000}},
         )),
    ]

    for pattern, service, endpoint, description, discovery_kwargs in route_defs:
        price_usd = get_pricing(service, endpoint)

        # Build discovery extension
        ext_kwargs = {}
        if "input" in discovery_kwargs:
            ext_kwargs["input"] = discovery_kwargs["input"]
        if "input_schema" in discovery_kwargs:
            ext_kwargs["input_schema"] = discovery_kwargs["input_schema"]
        if "path_params_schema" in discovery_kwargs:
            ext_kwargs["path_params_schema"] = discovery_kwargs["path_params_schema"]
        if "body_type" in discovery_kwargs:
            ext_kwargs["body_type"] = discovery_kwargs["body_type"]
        if "output" in discovery_kwargs:
            out = discovery_kwargs["output"]
            ext_kwargs["output"] = OutputConfig(example=out.get("example"))

        extensions = declare_discovery_extension(**ext_kwargs)

        routes[pattern] = {
            "accepts": {
                "scheme": "exact",
                "payTo": settings.settlement_wallet,
                "price": f"${price_usd}",
                "network": "eip155:8453",
            },
            "description": description,
            "mimeType": "application/json",
            "extensions": extensions,
        }

    return routes


def create_x402_middleware():
    """Create the appropriate middleware based on whether CDP key is configured."""

    if not settings.coinbase_cdp_api_key or not settings.settlement_wallet:
        logger.info("x402 dry-run mode: no CDP key or wallet configured")
        return _dry_run_middleware

    # Real x402 mode with CDP facilitator
    try:
        from x402 import x402ResourceServer
        from x402.http import HTTPFacilitatorClient
        from x402.http.middleware.fastapi import payment_middleware
        from x402.mechanisms.evm.exact import ExactEvmServerScheme
        from x402.extensions.bazaar import bazaar_resource_server_extension
        from cdp.x402 import create_facilitator_config

        facilitator_config = create_facilitator_config(
            api_key_id=settings.coinbase_cdp_api_key,
            api_key_secret=settings.coinbase_cdp_api_secret,
        )
        facilitator = HTTPFacilitatorClient(facilitator_config)
        server = x402ResourceServer(facilitator)
        server.register("eip155:*", ExactEvmServerScheme())
        server.register_extension(bazaar_resource_server_extension)

        routes = _build_routes_config()
        x402_mw = payment_middleware(routes, server, sync_facilitator_on_start=True)

        logger.info(f"x402 LIVE mode: {len(routes)} routes, CDP facilitator + Bazaar discovery, wallet {settings.settlement_wallet[:10]}...")

        async def live_middleware(request: Request, call_next):
            path = request.url.path
            if path in FREE_PATHS or path.startswith("/static"):
                return await call_next(request)
            try:
                return await x402_mw(request, call_next)
            except Exception as e:
                logger.error(f"x402 middleware error on {path}: {e}", exc_info=True)
                return await call_next(request)

        return live_middleware

    except Exception as e:
        logger.error(f"x402 SDK init failed, falling back to dry-run: {e}")
        return _dry_run_middleware


async def _dry_run_middleware(request: Request, call_next):
    """Serve data free, log what would be charged."""
    path = request.url.path

    if path in FREE_PATHS or path.startswith("/static"):
        return await call_next(request)

    svc_ep = _get_service_and_endpoint(path)
    if svc_ep is None:
        return await call_next(request)

    service, endpoint = svc_ep
    price_usd = get_pricing(service, endpoint)

    response = await call_next(request)
    response.headers["X-Fleet-Price-USD"] = f"{price_usd}"
    response.headers["X-Fleet-Payment"] = "dry-run"
    return response
