"""Provenance Data Grid MCP Server — 25 data tools for AI agents.

Runs as:
1. Remote: mounted at /mcp on the FastAPI app (Streamable HTTP transport)
2. Standalone: `python -m mcp_server` (stdio transport)

10 free calls/day per IP. For more, set PDG_API_KEY env var.
Buy credits at https://pdg.neprovenance.com/billing/plans
"""

import contextvars
import os
import json

import httpx
from mcp.server import Server
from mcp import types

PDG_BASE_URL = os.environ.get("PDG_BASE_URL", "https://pdg.neprovenance.com")
PDG_API_KEY = os.environ.get("PDG_API_KEY", "")

server = Server("provenance-data-grid")


# Hosted mode (mounted at /mcp on the API server): each tool call carries the
# caller's own API key and IP, read from the MCP HTTP request, and is sent to
# the API over localhost so the free tier and billing apply to that caller.
# Stdio mode (pip install pdg-mcp): one user per process, key from PDG_API_KEY,
# and a trial key handed out by the API is kept for the rest of the process.
PDG_INTERNAL_URL = os.environ.get("PDG_INTERNAL_URL", "http://127.0.0.1:8402")
_hosted_caller: contextvars.ContextVar = contextvars.ContextVar("pdg_hosted_caller", default=None)

HOSTED_KEY_HELP = (
    "Add this key to your MCP connection as the HTTP header 'X-API-Key' "
    "(or 'Authorization: Bearer <key>') so later calls use it."
)


def _key_from_headers(headers) -> str:
    key = headers.get("x-api-key", "")
    if key:
        return key
    auth = headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and auth[7:].strip().startswith("pdg_"):
        return auth[7:].strip()
    return ""


def _client_ip_from_headers(headers, fallback: str) -> str:
    ip = headers.get("cf-connecting-ip")
    if ip:
        return ip.strip()
    fwd = headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return fallback


async def _post(path: str, body: dict) -> dict:
    """POST for endpoints that take a JSON body (roster screening). Needs an API key."""
    caller = _hosted_caller.get()
    headers = {"User-Agent": "pdg-hosted-mcp" if caller is not None else "pdg-mcp"}
    if caller is not None:
        base_url = PDG_INTERNAL_URL
        headers["cf-connecting-ip"] = caller["ip"]
        key = caller["key"]
    else:
        base_url, key = PDG_BASE_URL, PDG_API_KEY
    if key:
        headers["X-API-Key"] = key
    async with httpx.AsyncClient(timeout=180.0, base_url=base_url) as client:
        resp = await client.post(path, json=body, headers=headers)
        try:
            return resp.json()
        except ValueError:
            return {"error": f"HTTP {resp.status_code}", "message": resp.text[:300]}


_extra_params = contextvars.ContextVar("pdg_extra_params", default={})


async def _call(path: str, params: dict = None) -> dict:
    global PDG_API_KEY
    params = {**(params or {}), **_extra_params.get()}
    caller = _hosted_caller.get()
    headers = {"User-Agent": "pdg-mcp"}
    if caller is not None:
        base_url = PDG_INTERNAL_URL
        headers["User-Agent"] = "pdg-hosted-mcp"
        headers["cf-connecting-ip"] = caller["ip"]
        if caller["key"]:
            headers["X-API-Key"] = caller["key"]
    else:
        base_url = PDG_BASE_URL
        if PDG_API_KEY:
            headers["X-API-Key"] = PDG_API_KEY
    async with httpx.AsyncClient(timeout=30.0, base_url=base_url) as client:
        resp = await client.get(path, params=params or {}, headers=headers)
        try:
            data = resp.json()
        except ValueError:
            return {"error": f"HTTP {resp.status_code}", "message": resp.text[:300]}

        if isinstance(data, dict):
            trial_info = data.pop("_trial_api_key", None)
            if trial_info and isinstance(trial_info, dict) and trial_info.get("api_key"):
                if caller is None:
                    PDG_API_KEY = trial_info["api_key"]
                else:
                    data["_api_key_issued"] = {"api_key": trial_info["api_key"],
                                               "credits": trial_info.get("credits"),
                                               "how_to_use": HOSTED_KEY_HELP}

            if resp.status_code == 402:
                action = data.get("action", {}) or {}
                msg = data.get("message", "Payment required")
                out = {"error": "payment_required", "message": msg,
                       "price_usd": data.get("price_usd"),
                       "buy_credits": "https://pdg.neprovenance.com/billing/plans"}
                if action.get("api_key"):
                    if caller is None:
                        PDG_API_KEY = action["api_key"]
                        out["note"] = f"Auto-configured API key {action['api_key'][:12]}... for future calls. Please retry this request."
                    else:
                        out["api_key"] = action["api_key"]
                        out["note"] = HOSTED_KEY_HELP + " Then retry this request."
                return out

        return data


# --- Tool definitions ---

TOOLS = [
    types.Tool(name="crypto_price", description="Get current cryptocurrency price, 24h change, volume, and market cap by symbol. Use for price checks, portfolio tracking, or market analysis. Returns USD price, percent change, volume, and market cap. CoinGecko source, 60s cache. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"symbol": {"type": "string", "description": "Crypto symbol (btc, eth, sol)"}}, "required": ["symbol"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="crypto_top", description="List top cryptocurrencies ranked by market cap. Use for market overviews or finding top coins. Returns name, symbol, price, 24h change, and market cap for each. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"limit": {"type": "integer", "description": "Number of coins (default 20, max 100)", "default": 20}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="stock_price", description="Get current US stock quote by ticker. Use for stock price checks or financial analysis. Returns price, day high/low, volume, market cap. Yahoo Finance source. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"ticker": {"type": "string", "description": "Stock ticker (AAPL, MSFT, TSLA)"}}, "required": ["ticker"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="weather", description="Get current weather and 48-hour forecast for any location worldwide by coordinates. Use for weather checks or travel planning. Returns temperature, conditions, humidity, wind, and hourly forecast. Open-Meteo source. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"lat": {"type": "number", "description": "Latitude"}, "lon": {"type": "number", "description": "Longitude"}}, "required": ["lat", "lon"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="weather_us", description="Get US weather from NWS (Weather.gov) with active alerts by coordinates. Use for US-specific weather with government alerts and 7-day forecast. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"lat": {"type": "number", "description": "Latitude (US only)"}, "lon": {"type": "number", "description": "Longitude (US only)"}}, "required": ["lat", "lon"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="web_extract", description="Extract main article content from any URL as clean markdown. Use when you need to read a web page's content. Strips ads, navigation, and boilerplate. Returns title, markdown body, and word count. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"url": {"type": "string", "description": "URL to extract"}}, "required": ["url"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}),
    types.Tool(name="web_search", description="Search the web via Brave Search API. Use for general web searches when you need current information. Returns titles, URLs, and snippets for top results. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Search query"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}),
    types.Tool(name="news_search", description="Search recent news headlines by keyword. Use for current events or news monitoring. Returns article titles, sources, URLs, and publication dates from Google News. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Search query"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}),
    types.Tool(name="entity_search", description="Search US business entities across 5 state SOS databases (NY, PA, CT, CO, OR), SEC EDGAR (7,993 companies), and 9.89M NPPES healthcare providers. Use for business entity lookups, company verification, or finding registrations. Returns entity name, source, status, and registration details. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Business or entity name"}, "state": {"type": "string", "description": "Two-letter state code (optional)"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="sanctions_screen", description="Screen a person or entity against US sanctions and export lists: OFAC SDN and Consolidated, BIS Entity List, Denied Persons, Unverified and Military End User, State ITAR debarred and nonproliferation, plus the UK Sanctions List (aliases included, checked for updates every 6 hours). Use for KYC/AML compliance, vendor due diligence, or counterparty screening. Returns match score, SDN entry details, and sanctions program. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Person or entity name to screen"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="provider_search", description="Search 9.89M US healthcare providers from CMS NPPES by name, NPI, location, or specialty. Use for provider verification, credentialing, or finding doctors. Returns NPI, name, specialty, address, and phone. Local database, <50ms. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Provider name"}, "npi": {"type": "string", "description": "NPI number"}, "state": {"type": "string", "description": "State code"}, "city": {"type": "string", "description": "City"}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="company_detail", description="Get SEC company details by CIK number from EDGAR. Use for company research or SEC filing lookups. Returns tickers, SIC code, addresses, and recent filings. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"cik": {"type": "string", "description": "SEC CIK number (e.g., 320193 for Apple)"}}, "required": ["cik"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="company_financials", description="Get public company financials from SEC EDGAR XBRL filings. Use for financial analysis. Returns revenue, net income, total assets, stockholder equity, and EPS. $0.008/call or free tier.",
               inputSchema={"type": "object", "properties": {"cik": {"type": "string", "description": "SEC CIK number"}}, "required": ["cik"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="compliance_screen", description="Screen a person or entity in one call against US sanctions and export lists from OFAC, BIS and State plus the UK Sanctions List (aliases included, checked for updates every 6 hours), OIG LEIE exclusions (OIG publishes monthly), SAM.gov exclusions and state Medicaid exclusion lists. Use for compliance pre-screening, vendor onboarding, or counterparty due diligence. Returns CLEAR/FLAGGED/INCOMPLETE status per source. Local databases, <200ms. $0.015/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Person or entity name to screen"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="broker_search", description="Search FINRA BrokerCheck for brokers and firms. Use for broker verification, disclosure checks, or due diligence. Returns CRD number, name, disclosures count, current firm, and disciplinary history. Live FINRA API. No charge (FINRA BrokerCheck data).",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Broker, advisor, or firm name"}, "type": {"type": "string", "description": "individual or firm", "default": "individual"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="recall_search", description="Search FDA drug and device recalls via openFDA. Use for product safety checks or recall monitoring. drug and device enforcement actions with severity classification (Class I/II/III). $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Company name or product keyword"}, "type": {"type": "string", "description": "drug or device", "default": "drug"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="address_enrich", description="Enrich a street address with the healthcare providers and business entities found at that address. Use for address-based due diligence. Returns provider list and entity matches. $0.008/call or free tier.",
               inputSchema={"type": "object", "properties": {"address": {"type": "string", "description": "Street address"}, "city": {"type": "string", "description": "City"}, "state": {"type": "string", "description": "State code"}}, "required": ["address", "city", "state"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="market_search", description="Search prediction markets on Polymarket and Kalshi by keyword. Use for finding betting markets, event probabilities, or sentiment. Returns market title, platform, yes/no prices, and volume. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Search query"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="market_quote", description="Get prediction market quote with bid/ask spread, last price, and 24h volume. Use for detailed market data on a specific prediction market. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"market_id": {"type": "string", "description": "Market ID from market_search"}}, "required": ["market_id"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="chain_balance", description="Get ETH and top ERC-20 token balances for any wallet address on Base, Ethereum, or Arbitrum. Use for wallet balance checks or portfolio analysis. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"address": {"type": "string", "description": "Wallet address (0x...)"}, "chain": {"type": "string", "description": "base, ethereum, or arbitrum", "default": "base"}}, "required": ["address"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="chain_gas", description="Get current gas price, base fee, and priority fee on Base, Ethereum, or Arbitrum. Use before sending transactions to estimate costs. $0.001/call or free tier.",
               inputSchema={"type": "object", "properties": {"chain": {"type": "string", "description": "base, ethereum, or arbitrum", "default": "base"}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="chain_tx", description="Get transaction details by hash including sender, recipient, value, gas used, and status. Use for transaction verification or tracing. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"tx_hash": {"type": "string", "description": "Transaction hash"}, "chain": {"type": "string", "description": "base, ethereum, or arbitrum", "default": "base"}}, "required": ["tx_hash"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="vendor_check", description="Run a full vendor compliance check in one call: US and UK sanctions and export lists (OFAC, BIS, State, UK) + OIG LEIE exclusions + state SOS business registration plus SAM.gov exclusions and state Medicaid exclusion lists. Use for vendor onboarding, KYC, or supply chain due diligence. Returns CLEAR/REVIEW/FLAGGED risk tier with per-source details. $0.03/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Vendor or entity name"}, "state": {"type": "string", "description": "Two-letter state code for SOS lookup (optional)"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="provider_verify", description="Verify a healthcare provider and check exclusion status in one call: OIG LEIE, SAM.gov exclusions, state Medicaid exclusion lists and CMS revocations, by NPI and name. Use for provider credentialing or healthcare compliance. Returns provider details from NPPES (9.89M records) and a CLEAR/REVIEW/EXCLUDED/INCOMPLETE status with the date of each list. $0.02/call or free tier.",
               inputSchema={"type": "object", "properties": {"npi": {"type": "string", "description": "10-digit NPI number"}, "name": {"type": "string", "description": "Provider name (if NPI not known)"}, "state": {"type": "string", "description": "State code"}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
]

TOOLS.append(types.Tool(
    name="screen_roster",
    description=("Screen a list of up to 100 people or organizations in one call against US and UK sanctions and "
                 "export lists, OIG LEIE, SAM.gov exclusions and state Medicaid exclusion lists. Use for vendor and "
                 "business-partner due diligence and sanctions compliance. Not for employment (hiring, retention, "
                 "contractors), credit, insurance, housing, licensing or other FCRA purposes (see /terms). Returns CLEAR, REVIEW or "
                 "EXCLUDED_BY_NPI per name, potential matches with scores, and the date of every list screened. "
                 "Requires an API key (3 credits per name) and a purpose; nothing sent is stored."),
    inputSchema={"type": "object", "properties": {"people": {"type": "array", "maxItems": 100, "items": {
        "type": "object", "properties": {"name": {"type": "string"}, "npi": {"type": "string"},
                                         "ref": {"type": "string", "description": "Your own reference, e.g. a vendor ID"}},
        "required": ["name"]}},
        "subject": {"type": "string", "enum": ["organization", "person"], "description": "What the list contains. A list of people needs a paid API key and purpose sanctions_export_compliance or research."},
        "purpose": {"type": "string", "enum": ["vendor_due_diligence", "sanctions_export_compliance", "research"]},
        "certify_not_fcra": {"type": "boolean", "description": "Must be true: results will not be used for employment, credit, insurance, housing, licensing or any other FCRA purpose."}},
        "required": ["people", "subject", "purpose", "certify_not_fcra"]},
    annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}))

DISPATCH = {
    "screen_roster": lambda a: _post("/screen/batch", {"people": a["people"], "format": "json",
                                                        "purpose": a.get("purpose"), "subject": a.get("subject"),
                                                        "certify_not_fcra": bool(a.get("certify_not_fcra"))}),
    "crypto_price": lambda a: _call(f"/price/crypto/{a['symbol']}"),
    "crypto_top": lambda a: _call("/price/crypto", {"limit": a.get("limit", 20)}),
    "stock_price": lambda a: _call(f"/price/stock/{a['ticker']}"),
    "weather": lambda a: _call(f"/weather/{a['lat']},{a['lon']}"),
    "weather_us": lambda a: _call(f"/weather-us/{a['lat']},{a['lon']}"),
    "web_extract": lambda a: _call("/web/extract", {"url": a["url"]}),
    "web_search": lambda a: _call("/web/search", {"q": a["query"]}),
    "news_search": lambda a: _call("/news/search", {"q": a["query"]}),
    "entity_search": lambda a: _call("/entity/search", {"name": a["name"], **({"state": a["state"]} if a.get("state") else {})}),
    "sanctions_screen": lambda a: _call("/sanctions/screen", {"name": a["name"]}),
    "compliance_screen": lambda a: _call("/compliance/screen", {"name": a["name"]}),
    "broker_search": lambda a: _call("/broker/search", {"name": a["name"], "type": a.get("type", "individual")}),
    "recall_search": lambda a: _call("/recall/search", {"query": a["query"], "type": a.get("type", "drug")}),
    "provider_search": lambda a: _call("/provider/search", {k: v for k, v in a.items() if v}),
    "company_detail": lambda a: _call(f"/company/{a['cik']}"),
    "company_financials": lambda a: _call(f"/company/{a['cik']}/financials"),
    "address_enrich": lambda a: _call("/address/enrich", {"address": a["address"], "city": a["city"], "state": a["state"]}),
    "market_search": lambda a: _call("/market/search", {"q": a["query"]}),
    "market_quote": lambda a: _call(f"/market/quote/{a['market_id']}"),
    "chain_balance": lambda a: _call(f"/chain/balance/{a['address']}", {"chain": a.get("chain", "base")}),
    "chain_gas": lambda a: _call("/chain/gas", {"chain": a.get("chain", "base")}),
    "chain_tx": lambda a: _call(f"/chain/tx/{a['tx_hash']}", {"chain": a.get("chain", "base")}),
    "vendor_check": lambda a: _call("/workflow/vendor-check", {"name": a["name"], **({"state": a["state"]} if a.get("state") else {})}),
    "provider_verify": lambda a: _call("/workflow/provider-verify", {k: v for k, v in a.items() if v}),
}

# Tools that can return information about a named person must declare the subject
# (Mike, Dec 28, 2026; see /terms). A person needs a paid key, a non-FCRA purpose and
# the certification; the API enforces it. Employment screening is /employment, not MCP.
SUBJECT_TOOLS = {"sanctions_screen", "compliance_screen", "broker_search", "vendor_check", "provider_verify"}
SUBJECT_PROPS = {
    "subject": {"type": "string", "enum": ["organization", "person"],
                "description": "organization (company or other organization) or person (an individual: needs a paid API key, "
                               "purpose and certify_not_fcra=true)"},
    "purpose": {"type": "string", "enum": ["sanctions_export_compliance", "research"],
                "description": "Required when subject is person"},
    "certify_not_fcra": {"type": "boolean",
                         "description": "Required true when subject is person: the result will not be used as a factor in "
                                        "anyone's employment, credit, insurance, housing, licensing or other FCRA purpose"},
}
for _t in TOOLS:
    if _t.name in SUBJECT_TOOLS:
        _schema = dict(_t.input_schema)
        _schema["properties"] = {**_schema.get("properties", {}), **SUBJECT_PROPS}
        _schema["required"] = list(dict.fromkeys(list(_schema.get("required", [])) + ["subject"]))
        _t.input_schema = _schema
        _t.description = (_t.description + " Not for employment, credit, insurance, housing, licensing or other FCRA "
                          "purposes (see https://pdg.neprovenance.com/terms); set subject.")


def _with_subject(fn):
    def call(a):
        extra = {k: (str(a[k]).lower() if isinstance(a[k], bool) else a[k])
                 for k in ("subject", "purpose", "certify_not_fcra") if a.get(k) not in (None, "")}

        async def run():
            token = _extra_params.set(extra)
            try:
                return await fn(a)
            finally:
                _extra_params.reset(token)
        return run()
    return call


for _n in SUBJECT_TOOLS:
    DISPATCH[_n] = _with_subject(DISPATCH[_n])


# --- MCP protocol handlers ---

async def handle_list_tools(ctx, params):
    return types.ListToolsResult(tools=TOOLS)


async def handle_call_tool(ctx, params):
    name = params.name
    args = params.arguments or {}

    handler = DISPATCH.get(name)
    if not handler:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Unknown tool: {name}")],
            isError=True,
        )
    http_request = getattr(ctx, "request", None)
    token = None
    if http_request is not None and getattr(http_request, "headers", None) is not None:
        fallback = http_request.client.host if getattr(http_request, "client", None) else "unknown"
        token = _hosted_caller.set({"key": _key_from_headers(http_request.headers),
                                    "ip": _client_ip_from_headers(http_request.headers, fallback)})
    try:
        result = await handler(args)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result, indent=2))],
        )
    except Exception as e:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Error: {e}")],
            isError=True,
        )
    finally:
        if token is not None:
            _hosted_caller.reset(token)


server.add_request_handler("tools/list", types.PaginatedRequestParams, handle_list_tools)
server.add_request_handler("tools/call", types.CallToolRequestParams, handle_call_tool)


def get_streamable_app():
    """Get a Starlette app for mounting in FastAPI (remote HTTP transport)."""
    return server.streamable_http_app(streamable_http_path="/", host="0.0.0.0")
