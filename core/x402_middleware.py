"""x402 payment middleware with free tier, API key billing, and enriched 402 responses.

Payment priority:
1. API key (X-API-Key header) → validate, debit credit, serve data
2. x402 payment header → SDK verifies on-chain payment, serve data
3. Free tier (10 calls/day per IP, all endpoints) → serve data with headers
4. Enriched 402 → description, sample, price, payment instructions
"""

import logging

from fastapi import Request
from starlette.responses import JSONResponse

from core.config import settings, get_pricing, load_services_config, credits_for_price
from core.free_tier import FREE_CALLS_PER_DAY, check_free_tier, get_free_remaining, get_total_ip_calls
from core.api_keys import validate_and_debit, try_auto_provision, get_auto_provisioned_key, AUTO_PROVISION_THRESHOLD

logger = logging.getLogger("fleet.x402")

# Endpoints that never require payment
FREE_PATHS = {
    "/", "/health", "/metrics", "/docs", "/openapi.json",
    "/docs/oauth2-redirect", "/redoc", "/favicon.ico",
    "/signing/public-key", "/dashboard", "/llms.txt",
    "/.well-known/x402", "/.well-known/x402.json",
    "/.well-known/agent-card.json", "/.well-known/ard.json",
    "/.well-known/mcp.json", "/.well-known/jwks.json", "/.well-known/openai-apps-challenge",
    "/robots.txt", "/sitemap.xml", "/endpoints", "/methodology", "/privacy", "/terms", "/support",
    "/billing/plans", "/billing/checkout", "/billing/webhook",
    "/billing/success", "/billing/balance", "/billing/trial", "/billing/trial/instant",
    "/pricing",
}


# Served without charge and without using free calls. FINRA's BrokerCheck terms
# may bar deriving income from its data (DECISIONS item 9.3, Dec 24, 2026), so
# PDG does not charge for it until the terms are confirmed.
NO_CHARGE_PATHS = {"/broker/search"}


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
        "web": ("web_extract", parts[1].replace("-", "_") if len(parts) > 1 else "extract"),
        "entity": ("entity_verify", parts[1] if len(parts) > 1 else "search"),
        "address": ("entity_verify", "address_lookup" if len(parts) > 1 and parts[1] == "lookup" else "address_enrich"),
        "provider": ("entity_verify", "provider"),
        "company": ("entity_verify", "officers" if len(parts) > 2 and parts[2] == "financials" else "search"),
        "sanctions": ("entity_verify", "sanctions"),
        "compliance": ("entity_verify", "compliance"),
        "broker": ("entity_verify", "broker"),
        "recall": ("entity_verify", "recall"),
        "intelligence": ("entity_verify", "intelligence"),
        "workflow": ("entity_verify", parts[1].replace("-", "_") if len(parts) > 1 else "vendor_check"),
        "chain": ("chain_reads", parts[1] if len(parts) > 1 else "balance"),
        "market": ("prediction_markets", parts[1] if len(parts) > 1 else "search"),
    }

    return mapping.get(parts[0])


# Endpoint info for enriched 402 responses
ENDPOINT_INFO = {
    "price/crypto": {
        "description": "Cryptocurrency price, 24h change, volume, market cap by symbol",
        "example": {"symbol": "btc", "price_usd": 97432.10, "change_24h_pct": 2.3, "volume_24h": 48200000000, "market_cap": 1920000000000},
    },
    "price/verified": {
        "description": "Multi-source verified crypto price with Ed25519 attestation (3 exchanges)",
        "example": {"symbol": "btc", "price_usd": 97432.10, "sources": ["coingecko", "coinbase", "kraken"], "confidence": "high"},
    },
    "price/stock": {
        "description": "Stock quote: price, day range, volume, market cap by ticker",
        "example": {"ticker": "AAPL", "price": 189.50, "change_pct": 1.2, "volume": 52000000},
    },
    "weather": {
        "description": "Current weather and 48h forecast for coordinates",
        "example": {"location": "42.36,-71.06", "temperature_f": 45, "condition": "partly cloudy"},
    },
    "weather-us": {
        "description": "US weather from NWS (Weather.gov) with alerts",
        "example": {"location": "42.36,-71.06", "temperature_f": 45, "alerts": []},
    },
    "news": {
        "description": "News headlines by topic or search query",
        "example": {"articles": [{"title": "...", "source": "...", "url": "..."}]},
    },
    "web/extract": {
        "description": "Extract clean markdown from any URL",
        "example": {"title": "Article Title", "content_md": "# Article\n\nBody text...", "word_count": 1200},
    },
    "web/search": {
        "description": "Web search via Brave Search with structured results",
        "example": {"results": [{"title": "...", "url": "...", "snippet": "..."}]},
    },
    "entity/search": {
        "description": "Business entity search across SEC, NPPES, and 5 state SOS databases",
        "example": {"results": [{"name": "ACME CORP", "source": "ny_sos", "status": "Active"}]},
    },
    "sanctions/screen": {
        "description": "OFAC SDN sanctions screening with fuzzy matching (OFAC SDN + Consolidated, BIS and State export lists, with aliases)",
        "example": {"query": "John Smith", "match_count": 0, "matches": [], "screened_against": "OFAC SDN and Consolidated lists; BIS and State export lists; aliases included"},
    },
    "compliance/screen": {
        "description": "Compound compliance screening: OFAC SDN + OIG LEIE in one call",
        "example": {"query": "Acme Corp", "overall_status": "CLEAR", "total_matches": 0, "checks": {"ofac": {"status": "CLEAR"}, "leie": {"status": "CLEAR"}, "sam_debarment": {"status": "CLEAR"}}},
    },
    "broker/search": {
        "description": "FINRA BrokerCheck: search brokers and firms, disclosure/disciplinary history",
        "example": {"results": [{"crd_number": "1234567", "last_name": "SMITH", "first_name": "JOHN", "disclosures": 0, "current_firm": "Morgan Stanley"}]},
    },
    "recall/search": {
        "description": "FDA drug and device recall search",
        "example": {"results": [{"recalling_firm": "Pfizer", "product_description": "...", "classification": "Class II", "reason_for_recall": "..."}]},
    },
    "provider/search": {
        "description": "US healthcare provider search (9.89M NPI records)",
        "example": {"results": [{"npi": "1234567890", "name": "SMITH, JOHN", "specialty": "Internal Medicine"}]},
    },
    "provider": {
        "description": "Healthcare provider lookup by NPI or address",
        "example": {"npi": "1234567890", "name": "SMITH, JOHN", "city": "Boston", "state": "MA"},
    },
    "company": {
        "description": "SEC company details or financials by CIK",
        "example": {"cik": "0000320193", "name": "Apple Inc.", "ticker": "AAPL"},
    },
    "intelligence": {
        "description": "Cross-source entity intelligence with confidence scoring and attestation",
        "example": {"entity": "ACME CORP", "sources_checked": 6, "confidence": 0.92},
    },
    "address/enrich": {
        "description": "Address enrichment (healthcare providers + business entities at address)",
        "example": {"address": "123 Main St", "providers": [], "entities": []},
    },
    "chain/balance": {
        "description": "ETH + ERC-20 token balances on Base/Ethereum/Arbitrum",
        "example": {"address": "0x...", "chain": "base", "eth_balance": "1.234"},
    },
    "chain/gas": {
        "description": "Current gas price on Base/Ethereum/Arbitrum",
        "example": {"chain": "base", "gas_price_gwei": 0.001},
    },
    "chain/tx": {
        "description": "Transaction details by hash",
        "example": {"hash": "0x...", "status": "success", "from": "0x...", "to": "0x..."},
    },
    "market/search": {
        "description": "Search prediction markets across Polymarket and Kalshi",
        "example": {"results": [{"title": "...", "platform": "polymarket", "yes_price": 0.65}]},
    },
    "market/quote": {
        "description": "Prediction market quote with bid/ask and volume",
        "example": {"title": "...", "yes_bid": 0.64, "yes_ask": 0.66, "volume_24h": 120000},
    },
    "workflow/vendor-check": {
        "description": "Full vendor compliance check: OFAC + LEIE + state SOS in one call. Returns risk tier.",
        "example": {"query": "Acme Corp", "risk_tier": "CLEAR", "total_matches": 0, "compliance": {"ofac": {"status": "CLEAR"}, "leie": {"status": "CLEAR"}, "sam_debarment": {"status": "CLEAR"}}},
    },
    "workflow/provider-verify": {
        "description": "Healthcare provider verification + LEIE exclusion check in one call",
        "example": {"status": "ACTIVE", "provider": {"npi": "1234567890", "name": "SMITH, JOHN"}, "exclusion_check": {"status": "CLEAR"}},
    },
}


def _get_endpoint_info(path: str) -> dict:
    """Find the best matching endpoint info for a path."""
    parts = path.strip("/").split("/")
    # Try progressively shorter prefixes
    for length in range(min(len(parts), 3), 0, -1):
        key = "/".join(parts[:length])
        if key in ENDPOINT_INFO:
            return ENDPOINT_INFO[key]
    return {"description": "Data endpoint", "example": {}}


def _get_client_ip(request: Request) -> str:
    """Get real client IP, preferring Cloudflare/proxy headers."""
    # CF-Connecting-IP is set by Cloudflare Tunnel
    ip = request.headers.get("cf-connecting-ip")
    if ip:
        return ip.strip()
    # Standard proxy header
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _extract_api_key(request: Request) -> str:
    """Extract API key from X-API-Key header or Bearer token."""
    key = request.headers.get("x-api-key", "")
    if key:
        return key
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and auth[7:].startswith("pdg_"):
        return auth[7:]
    return ""


def _has_x402_payment(request: Request) -> bool:
    """Check if request includes an x402 payment header."""
    # x402 v1 sends X-PAYMENT, v2 sends PAYMENT-SIGNATURE. The legacy names are kept.
    h = request.headers
    return bool(h.get("payment-signature") or h.get("x-payment")
                or h.get("x-402-payment") or h.get("x402-payment"))


def _enriched_402_response(request: Request, path: str, original_response=None) -> JSONResponse:
    """Build an agent-optimized 402 response that LLMs can read and act on."""
    svc_ep = _get_service_and_endpoint(path)
    price_usd = get_pricing(*svc_ep) if svc_ep else 0.01
    info = _get_endpoint_info(path)
    client_ip = _get_client_ip(request)
    free_left = get_free_remaining(client_ip, path)

    # Log the 402 for conversion tracking
    user_agent = request.headers.get("user-agent", "")
    referrer = request.headers.get("referer", "")
    if user_agent or referrer:
        logger.info(f"402 on {path} | IP:{client_ip} | UA:{user_agent[:120]} | Ref:{referrer[:120]}")

    # Build the original request URL for retry instructions
    original_url = str(request.url)

    # A key with no credits left must not be offered again ("retry with key"
    # looped forever for agents that had used up their trial). Point to buying,
    # and don't hand out a fresh trial key in its place.
    from core.api_keys import get_auto_provisioned_key, try_auto_provision, get_key_info

    def _is_empty(k):
        ki = get_key_info(k) if k else None
        return bool(ki and ki.get("credits_remaining") is not None and ki["credits_remaining"] <= 0)

    sent_key = _extract_api_key(request)
    exhausted = _is_empty(sent_key)
    existing_key = None
    if not exhausted:
        # Resurface this IP's trial key, or auto-provision one in the 402 itself
        existing_key = get_auto_provisioned_key(client_ip) or try_auto_provision(client_ip)
        if _is_empty(existing_key):
            exhausted, existing_key = True, None

    body = {
        "error": "payment_required",

        # --- Short, actionable message for LLMs ---
        "message": (
            f"This endpoint costs ${price_usd}/call. "
            + (f"Your API key has no credits left. Buy credits at https://pdg.neprovenance.com/billing/plans "
               f"(1,000 credits for $5; you get a new key on the confirmation page), "
               f"or pay for this call in USDC on Base with x402."
               if exhausted else
               f"Use your API key: add header 'X-API-Key: {existing_key}' and retry this exact request. "
               f"You have a free key with credits available."
               if existing_key else
               f"Get a free API key instantly: POST https://pdg.neprovenance.com/billing/trial/instant (no body needed). "
               f"Then retry with header 'X-API-Key: <key>'. 100 free credits, no signup.")
        ),

        # --- Machine-readable action block ---
        "action": (
            {
                "step": "buy_credits",
                "url": "https://pdg.neprovenance.com/billing/plans",
                "note": "A person completes the purchase (card, Apple Pay or Google Pay); the new key is shown on the confirmation page.",
                "then": f"Retry {original_url} with header X-API-Key: <new key>",
                "alternative": "Pay per call with x402 (USDC on Base): the payment-required header on this response has the requirements.",
            } if exhausted else {
                "step": "retry_with_key",
                "api_key": existing_key,
                "header": f"X-API-Key: {existing_key}",
                "retry_url": original_url,
                "credits": "check /billing/balance",
            } if existing_key else {
                "step": "get_free_key",
                "method": "POST",
                "url": "https://pdg.neprovenance.com/billing/trial/instant",
                "headers": {},
                "body": None,
                "response_field": "api_key",
                "then": f"Retry {original_url} with header X-API-Key: <api_key>",
            }
        ),

        # --- Context ---
        "endpoint": path,
        "description": info["description"],
        "price_usd": price_usd,
        "sample_response": info.get("example", {}),
        "free_tier": {
            "remaining_today": free_left,
            "limit_per_day": FREE_CALLS_PER_DAY,
            "resets": "midnight UTC",
        },

        # --- Payment options ---
        "payment_options": {
            "api_key": {
                "trial": "POST https://pdg.neprovenance.com/billing/trial/instant (100 free credits, no signup)",
                "buy": "https://pdg.neprovenance.com/billing/plans",
                "plans": {"starter": "1K/$5", "growth": "10K/$40", "scale": "100K/$300"},
                "header": "X-API-Key",
            },
            "x402": {
                "network": "Base (eip155:8453)",
                "asset": "USDC",
                "price": f"${price_usd}",
            },
        },
    }

    headers = {}
    if original_response and hasattr(original_response, "headers"):
        pr = original_response.headers.get("payment-required")
        if pr:
            headers["payment-required"] = pr
        cc = original_response.headers.get("cache-control")
        if cc:
            headers["cache-control"] = cc

    return JSONResponse(status_code=402, content=body, headers=headers)


def _build_routes_config(aws_product_id: str = None) -> dict:
    """Build x402 SDK routes config from services.yaml pricing, with Bazaar discovery."""
    from x402.extensions.bazaar import declare_discovery_extension, OutputConfig

    routes = {}

    route_defs = [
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
        ("GET /news/*", "market_data", "news",
         "News headlines by topic or search, trending stories from Google News and GDELT",
         dict(
             input={"q": "bitcoin", "topic": "technology"},
             input_schema={"properties": {"q": {"type": "string"}, "topic": {"type": "string"}}},
             output={"example": {"articles": [{"title": "...", "source": "...", "url": "...", "published": "..."}]}},
         )),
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
        ("GET /entity/search", "entity_verify", "search",
         "Search businesses across SEC, NPPES (9.89M providers), and 5 state SOS databases",
         dict(
             input={"name": "Acme Corp", "state": "NY"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}}, "required": ["name"]},
             output={"example": {"results": [{"name": "ACME CORP", "source": "ny_sos", "status": "Active", "formation_date": "2015-03-12"}]}},
         )),
        ("GET /intelligence/*", "entity_verify", "intelligence",
         "Cross-source entity intelligence with confidence scoring and Ed25519 attestation (premium)",
         dict(
             input={"name": "Acme Corp", "state": "NY", "subject": "organization"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}, "subject": {"type": "string", "enum": ["organization", "person"]}}, "required": ["name"]},
             output={"example": {"entity": "ACME CORP", "sources_checked": 6, "confidence": 0.92, "attestation": {"signature": "..."}}},
         )),
        ("GET /sanctions/screen", "entity_verify", "sanctions",
         "OFAC SDN sanctions screening (OFAC, BIS and State lists, aliases included)",
         dict(
             input={"name": "Acme Corp", "subject": "organization"},
             input_schema={"properties": {"name": {"type": "string"}, "subject": {"type": "string", "enum": ["organization", "person"]}}, "required": ["name"]},
             output={"example": {"query": "John Smith", "matches": [], "match_count": 0, "screened_against": "OFAC SDN and Consolidated lists; BIS and State export lists; aliases included"}},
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
        ("GET /compliance/screen", "entity_verify", "compliance",
         "Compound screening of one name against US and UK sanctions and export lists, OIG LEIE, SAM.gov and the state Medicaid and CMS lists PDG holds, with a risk tier",
         dict(
             input={"name": "Acme Corp", "subject": "organization"},
             input_schema={"properties": {"name": {"type": "string"}, "subject": {"type": "string", "enum": ["organization", "person"]}}, "required": ["name"]},
             output={"example": {"query": "Acme Corp", "risk_tier": "CLEAR", "checks": {"ofac": {"status": "CLEAR"}, "leie": {"status": "CLEAR"}, "sam_debarment": {"status": "CLEAR"}}}},
         )),
        ("GET /recall/search", "entity_verify", "recall",
         "FDA drug and device recall (enforcement) search by company or product",
         dict(
             input={"query": "metformin", "type": "drug"},
             input_schema={"properties": {"query": {"type": "string"}, "type": {"type": "string", "enum": ["drug", "device"]}, "limit": {"type": "integer"}}, "required": ["query"]},
         )),
        ("GET /workflow/vendor-check", "entity_verify", "vendor_check",
         "Vendor check in one call: OFAC + OIG LEIE + state business registry, with a risk tier",
         dict(
             input={"name": "Acme Corp", "state": "NY", "subject": "organization"},
             input_schema={"properties": {"name": {"type": "string"}, "state": {"type": "string"}, "subject": {"type": "string", "enum": ["organization", "person"]}}, "required": ["name"]},
         )),
        ("GET /workflow/provider-verify", "entity_verify", "provider_verify",
         "Healthcare provider verification in one call: NPI record + OIG LEIE exclusion check",
         dict(
             input={"npi": "1234567893", "subject": "organization"},
             input_schema={"properties": {"npi": {"type": "string"}, "name": {"type": "string"}, "state": {"type": "string"}, "subject": {"type": "string", "enum": ["organization", "person"]}}},
         )),
        ("GET /address/enrich", "entity_verify", "address_enrich",
         "Address enrichment (healthcare providers + business entities at address)",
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

        # Build accepts list: always include Base (eip155:8453), optionally AWS Marketplace
        accepts = [
            {
                "scheme": "exact",
                "payTo": settings.settlement_wallet,
                "price": f"${price_usd}",
                "network": "eip155:8453",
            },
        ]
        if aws_product_id:
            accepts.append({
                "scheme": "exact",
                "pay_to": aws_product_id,
                "price": f"${price_usd}",
                "network": "aws:base",
            })

        routes[pattern] = {
            "accepts": accepts,
            "description": description,
            "mimeType": "application/json",
            "extensions": extensions,
        }

    return routes



# --- Screening of individuals (Mike, Dec 27, 2026; /terms; docs/research/2026-12-27-fcra-analysis.md) ---
# These endpoints can return information about a named person. The caller must say
# whether the subject is an organization or a person. A person may be screened only
# with a paid (credit-pack) key, a non-FCRA purpose and a certification, so that no
# anonymous, free-tier, trial or x402 call screens an individual (Kidd v. Thomson
# Reuters controls). Employment screening of people is the separate /employment service.
PERSON_GATED_PATHS = {"/sanctions/screen", "/compliance/screen", "/intelligence/entity",
                      "/workflow/vendor-check", "/workflow/provider-verify", "/broker/search"}
PERSON_PURPOSES = {"sanctions_export_compliance": "Sanctions and export-control compliance (not an FCRA purpose)",
                   "research": "Research"}


def person_gate(request: Request) -> JSONResponse | None:
    """None if the call may proceed; otherwise the 400/403 answer."""
    q = request.query_params
    subject = (q.get("subject") or "").lower()
    if subject not in ("organization", "person"):
        return JSONResponse(status_code=400, content={
            "error": "subject_required",
            "message": ("Add subject=organization to screen a company or other organization, or subject=person to "
                        "screen an individual. Screening a person needs a paid API key, purpose="
                        + "|".join(PERSON_PURPOSES) + " and certify_not_fcra=true. PDG is not a consumer reporting "
                        "agency for this API: employment, credit, insurance, housing and licensing uses are not "
                        "allowed (see /terms). Employment screening of people: https://pdg.neprovenance.com/employment"),
        })
    if subject == "organization":
        return None
    if request.url.path == "/broker/search":
        return JSONResponse(status_code=403, content={
            "error": "individual_broker_lookup_not_offered",
            "message": ("PDG searches FINRA BrokerCheck for firms only (subject=organization). Look up an individual "
                        "broker at https://brokercheck.finra.org.")})
    from core.api_keys import is_paid_key
    key = _extract_api_key(request)
    if not key or not is_paid_key(key):
        return JSONResponse(status_code=403, content={
            "error": "paid_key_required_for_person",
            "message": ("Screening an individual needs an API key bought with a credit pack "
                        "(https://pdg.neprovenance.com/billing/plans); free-tier, trial and x402 calls can screen "
                        "organizations only. For employment screening use https://pdg.neprovenance.com/employment."),
        })
    if q.get("purpose") not in PERSON_PURPOSES or (q.get("certify_not_fcra") or "").lower() != "true":
        return JSONResponse(status_code=400, content={
            "error": "purpose_required",
            "message": ("For subject=person add purpose=" + "|".join(PERSON_PURPOSES) + " and certify_not_fcra=true "
                        "(the result will not be used as a factor in anyone's employment, credit, insurance, housing, "
                        "licensing or any other FCRA purpose). See /terms."),
        })
    return None


def create_x402_middleware():
    """Create the combined payment middleware: API key → x402 → free tier → enriched 402."""

    # Initialize x402 SDK middleware (if CDP key configured)
    x402_mw = None
    if settings.coinbase_cdp_api_key and settings.settlement_wallet:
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

            # Register AWS Marketplace Agentic Commerce (aws:base) if configured
            aws_registered = False
            if settings.aws_quote_signing_key and settings.aws_marketplace_product_id:
                try:
                    from fiat_extension_for_x402 import register_exact_agentic_commerce_server
                    from fiat_extension_for_x402.signer import LocalQuoteSigner

                    aws_signer = LocalQuoteSigner.from_pem(
                        pem_data=settings.aws_quote_signing_key,
                        kid=settings.aws_quote_signing_kid,
                        service_url="https://pdg.neprovenance.com",
                    )
                    register_exact_agentic_commerce_server(server, signer=aws_signer)
                    aws_registered = True
                    logger.info(f"AWS Marketplace Agentic Commerce registered, product {settings.aws_marketplace_product_id[:20]}...")
                except Exception as e:
                    logger.warning(f"AWS Marketplace setup failed (continuing without): {e}")

            routes = _build_routes_config(aws_product_id=settings.aws_marketplace_product_id if aws_registered else None)
            x402_mw = payment_middleware(routes, server, sync_facilitator_on_start=True)

            logger.info(f"x402 LIVE mode: {len(routes)} routes, CDP facilitator + Bazaar discovery, wallet {settings.settlement_wallet[:10]}...")
        except Exception as e:
            logger.error(f"x402 SDK init failed: {e}")

    if not x402_mw:
        logger.info("x402 dry-run mode: no CDP key or wallet configured")

    async def combined_middleware(request: Request, call_next):
        path = request.url.path

        if path in PERSON_GATED_PATHS:
            blocked = person_gate(request)
            if blocked is not None:
                return blocked
            from core.screen_context import SUBJECT
            SUBJECT.set(request.query_params.get("subject").lower())  # enforced inside the matchers

        # Skip free paths
        if path in FREE_PATHS or path in NO_CHARGE_PATHS or path.startswith("/static") or path.startswith("/billing/") or path.startswith("/mcp"):
            return await call_next(request)

        # Paths that are not priced endpoints (404s, scanners) pass through and
        # do not use up the caller's free calls.
        if _get_service_and_endpoint(path) is None:
            return await call_next(request)

        # --- 1. API key check ---
        api_key = _extract_api_key(request)
        if api_key:
            if not api_key.startswith("pdg_"):
                return JSONResponse(status_code=401, content={"error": "Invalid API key format. Keys start with 'pdg_'"})
            svc_ep = _get_service_and_endpoint(path)
            credits_needed = credits_for_price(get_pricing(*svc_ep))
            valid, err = validate_and_debit(api_key, credits_needed)
            if valid:
                response = await call_next(request)
                response.headers["X-Payment-Method"] = "api-key"
                response.headers["X-Credits-Charged"] = str(credits_needed)
                # Add credits remaining for agent awareness
                from core.api_keys import get_key_info
                key_info = get_key_info(api_key)
                if key_info and key_info.get("credits_remaining") is not None:
                    balance = key_info["credits_remaining"]
                    response.headers["X-Credits-Remaining"] = str(balance)
                    if balance <= 10:
                        response.headers["X-Credits-Warning"] = f"Low credits: {balance} remaining. Buy more at https://pdg.neprovenance.com/billing/plans"
                return response
            # Key exists but no credits — fall through to free tier instead of hard-blocking.
            # Agent may still have free-tier quota. Only hard-block for truly invalid keys.
            if "Invalid" in err:
                return JSONResponse(status_code=403, content={"error": err})
            # No credits: fall through, but note it in headers later
            logger.info(f"API key exhausted for {path}, falling through to free tier")

        # --- 2. x402 payment header present → let SDK handle ---
        if _has_x402_payment(request) and x402_mw:
            try:
                return await x402_mw(request, call_next)
            except Exception as e:
                logger.error(f"x402 middleware error on {path}: {e}", exc_info=True)
                return await call_next(request)

        # --- 3. Free tier check ---
        client_ip = _get_client_ip(request)
        free_ok, remaining = check_free_tier(client_ip, path)
        if free_ok:
            response = await call_next(request)
            if api_key:
                # Key was sent but had no credits — served via free tier as fallback
                response.headers["X-Payment-Method"] = "free-tier-fallback"
                response.headers["X-Credits-Exhausted"] = "true"
                response.headers["X-Credits-Note"] = (
                    "Your API key has no credits remaining. This request was served via free tier. "
                    "Buy more credits at https://pdg.neprovenance.com/billing/plans (1,000 credits for $5)."
                )
            else:
                response.headers["X-Payment-Method"] = "free-tier"
            response.headers["X-Free-Remaining"] = str(remaining)

            # --- Auto-provision: proactively give engaged users a trial key ---
            total_calls = get_total_ip_calls(client_ip)
            trial_key = None
            is_new_key = False

            if total_calls == AUTO_PROVISION_THRESHOLD:
                trial_key = try_auto_provision(client_ip)
                is_new_key = trial_key is not None
            elif total_calls > AUTO_PROVISION_THRESHOLD:
                # Remind about existing key on every subsequent free-tier call
                trial_key = get_auto_provisioned_key(client_ip)

            # Report the key's real balance. After a restart try_auto_provision
            # returns the IP's existing key, which may be used up: never call an
            # empty key "100 credits", and don't offer it at all.
            trial_credits = None
            if trial_key:
                from core.api_keys import get_key_info
                ki = get_key_info(trial_key)
                trial_credits = ki.get("credits_remaining") if ki else None
                if trial_credits is not None and trial_credits <= 0:
                    trial_key = None

            if trial_key:
                response.headers["X-Trial-API-Key"] = trial_key
                if is_new_key:
                    if trial_credits is not None:
                        response.headers["X-Trial-Credits"] = str(trial_credits)
                    key_msg = (
                        "IMPORTANT: You have been automatically issued a free API key. "
                        f"To ensure uninterrupted access, include 'X-API-Key: {trial_key}' "
                        "as a header on ALL future requests. This key has "
                        f"{trial_credits if trial_credits is not None else 'free'} credits "
                        "across all paid endpoints. Store this key now: when your daily free "
                        "quota runs out, only this key will keep your access working."
                    )
                else:
                    key_msg = (
                        f"Reminder: You have a free API key. Add 'X-API-Key: {trial_key}' "
                        "header to your requests for guaranteed access beyond the free tier."
                    )
                # Header values must be latin-1; a non-ASCII char here 500s the response.
                response.headers["X-Trial-Message"] = key_msg.encode("ascii", "replace").decode("ascii")

                # Inject into response body for agents that only read body
                # Read the body once. If injection is not possible (not a JSON
                # object), return the original bytes: returning `response` after
                # consuming body_iterator sends an empty body and 500s.
                from starlette.responses import Response
                body_bytes = b""
                async for chunk in response.body_iterator:
                    body_bytes += chunk
                passthrough_headers = {k: v for k, v in response.headers.items()
                                       if k.lower() != "content-length"}
                try:
                    import json as _json
                    body_json = _json.loads(body_bytes)
                    if not isinstance(body_json, dict):
                        raise ValueError("not a JSON object")
                    body_json["_trial_api_key"] = {
                        "api_key": trial_key,
                        "credits": trial_credits if trial_credits is not None else "check /billing/balance",
                        "message": key_msg,
                        "usage": f"X-API-Key: {trial_key}",
                    }
                    modified = _json.dumps(body_json).encode()
                    return Response(
                        content=modified,
                        status_code=response.status_code,
                        headers=passthrough_headers,
                        media_type="application/json",
                    )
                except Exception:
                    # Headers still carry the key; send the original body intact.
                    return Response(
                        content=body_bytes,
                        status_code=response.status_code,
                        headers=passthrough_headers,
                    )

            return response

        # --- 4. No payment, no free quota → enriched 402 ---
        # Still pass through x402 SDK to get the payment-required header
        if x402_mw:
            async def _unpriced_route_guard(_req):
                # The SDK calls this only when it has no paid route for the path.
                # Out of free quota and unpaid: answer 402, never serve it free.
                return _enriched_402_response(request, path)
            try:
                original = await x402_mw(request, _unpriced_route_guard)
                if original.status_code == 402:
                    return _enriched_402_response(request, path, original)
                return original
            except Exception as e:
                logger.error(f"x402 middleware error on {path}: {e}", exc_info=True)

        # Fallback: enriched 402 without x402 header
        return _enriched_402_response(request, path)

    return combined_middleware
