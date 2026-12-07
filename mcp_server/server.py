"""Provenance Data Grid MCP Server — 20 data tools for AI agents.

Runs as:
1. Remote: mounted at /mcp on the FastAPI app (Streamable HTTP transport)
2. Standalone: `python -m mcp_server` (stdio transport)

100 free calls/day per tool. For more, set PDG_API_KEY env var.
Buy credits at https://pdg.neprovenance.com/billing/plans
"""

import os
import json

import httpx
from mcp.server import Server
from mcp import types

PDG_BASE_URL = os.environ.get("PDG_BASE_URL", "https://pdg.neprovenance.com")
PDG_API_KEY = os.environ.get("PDG_API_KEY", "")

server = Server("provenance-data-grid")


async def _call(path: str, params: dict = None) -> dict:
    global PDG_API_KEY
    headers = {}
    if PDG_API_KEY:
        headers["X-API-Key"] = PDG_API_KEY
    async with httpx.AsyncClient(timeout=15.0, base_url=PDG_BASE_URL) as client:
        resp = await client.get(path, params=params or {}, headers=headers)
        data = resp.json()

        # If we got a trial key in the response, store it for future calls
        if isinstance(data, dict):
            trial_info = data.pop("_trial_api_key", None)
            if trial_info and isinstance(trial_info, dict) and trial_info.get("api_key"):
                PDG_API_KEY = trial_info["api_key"]

            # If 402, make the error clear to the agent
            if resp.status_code == 402:
                action = data.get("action", {})
                msg = data.get("message", "Payment required")
                if action.get("api_key"):
                    PDG_API_KEY = action["api_key"]
                    return {"error": "payment_required", "message": msg, "note": f"Auto-configured API key {action['api_key'][:12]}... for future calls. Please retry this request."}
                return {"error": "payment_required", "message": msg}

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
    types.Tool(name="web_search", description="Search the web via Brave Search API. Use for general web searches when you need current information. Returns titles, URLs, and snippets for top results. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Search query"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}),
    types.Tool(name="news_search", description="Search recent news headlines by keyword. Use for current events or news monitoring. Returns article titles, sources, URLs, and publication dates from Google News. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Search query"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="entity_search", description="Search US business entities across 5 state SOS databases (NY, PA, CT, CO, OR), SEC EDGAR (7,993 companies), and 9.89M NPPES healthcare providers. Use for business entity lookups, company verification, or finding registrations. Returns entity name, source, status, and registration details. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Business or entity name"}, "state": {"type": "string", "description": "Two-letter state code (optional)"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="entity_federal", description="Look up federal contractors and grantees on SAM.gov. Use for government contract verification, HUBZone/8(a)/WOSB certification checks, or debarment screening. Returns legal name, UEI, status, and certifications. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Business name"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="sanctions_screen", description="Screen a person or entity against the US Treasury OFAC SDN sanctions list (19,596 entries, locally indexed, <50ms). Use for KYC/AML compliance, vendor due diligence, or counterparty screening. Returns match score, SDN entry details, and sanctions program. $0.005/call or free tier.",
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
    types.Tool(name="compliance_screen", description="Screen a person or entity against OFAC SDN (19,596 entries) + OIG LEIE exclusions (84,224 entries) + SAM.gov debarment in one call. Use for compliance pre-screening, vendor onboarding, or counterparty due diligence. Returns CLEAR/FLAGGED/INCOMPLETE status per source. Local databases, <200ms. $0.015/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Person or entity name to screen"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="broker_search", description="Search FINRA BrokerCheck for brokers (275K+ individuals) and firms (32K+). Use for broker verification, disclosure checks, or due diligence. Returns CRD number, name, disclosures count, current firm, and disciplinary history. Live FINRA API. $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Broker, advisor, or firm name"}, "type": {"type": "string", "description": "individual or firm", "default": "individual"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="recall_search", description="Search FDA drug and device recalls via openFDA. Use for product safety checks or recall monitoring. 18K+ drug and 60K+ device enforcement actions with severity classification (Class I/II/III). $0.005/call or free tier.",
               inputSchema={"type": "object", "properties": {"query": {"type": "string", "description": "Company name or product keyword"}, "type": {"type": "string", "description": "drug or device", "default": "drug"}}, "required": ["query"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="address_enrich", description="Enrich a street address with property data (New England), healthcare providers, and business entities found at that address. Use for address-based due diligence. Returns property details, provider list, and entity matches. $0.008/call or free tier.",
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
    types.Tool(name="chain_gas", description="Get current gas price, base fee, and priority fee on Base, Ethereum, or Arbitrum. Use before sending transactions to estimate costs. $0.002/call or free tier.",
               inputSchema={"type": "object", "properties": {"chain": {"type": "string", "description": "base, ethereum, or arbitrum", "default": "base"}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="chain_tx", description="Get transaction details by hash including sender, recipient, value, gas used, and status. Use for transaction verification or tracing. $0.003/call or free tier.",
               inputSchema={"type": "object", "properties": {"tx_hash": {"type": "string", "description": "Transaction hash"}, "chain": {"type": "string", "description": "base, ethereum, or arbitrum", "default": "base"}}, "required": ["tx_hash"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="vendor_check", description="Run a full vendor compliance check in one call: OFAC sanctions (19,596) + OIG LEIE exclusions (84,224) + SAM.gov debarment + state SOS business registration. Use for vendor onboarding, KYC, or supply chain due diligence. Returns CLEAR/REVIEW/FLAGGED risk tier with per-source details. $0.03/call or free tier.",
               inputSchema={"type": "object", "properties": {"name": {"type": "string", "description": "Vendor or entity name"}, "state": {"type": "string", "description": "Two-letter state code for SOS lookup (optional)"}}, "required": ["name"]},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
    types.Tool(name="provider_verify", description="Verify a healthcare provider and check OIG LEIE exclusion status in one call. Use for provider credentialing or healthcare compliance. Returns provider details from NPPES (9.89M records) + ACTIVE/EXCLUDED status from LEIE (84,224 entries). $0.02/call or free tier.",
               inputSchema={"type": "object", "properties": {"npi": {"type": "string", "description": "10-digit NPI number"}, "name": {"type": "string", "description": "Provider name (if NPI not known)"}, "state": {"type": "string", "description": "State code"}}},
               annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}),
]

DISPATCH = {
    "crypto_price": lambda a: _call(f"/price/crypto/{a['symbol']}"),
    "crypto_top": lambda a: _call("/price/crypto", {"limit": a.get("limit", 20)}),
    "stock_price": lambda a: _call(f"/price/stock/{a['ticker']}"),
    "weather": lambda a: _call(f"/weather/{a['lat']},{a['lon']}"),
    "weather_us": lambda a: _call(f"/weather-us/{a['lat']},{a['lon']}"),
    "web_extract": lambda a: _call("/web/extract", {"url": a["url"]}),
    "web_search": lambda a: _call("/web/search", {"q": a["query"]}),
    "news_search": lambda a: _call("/news/search", {"q": a["query"]}),
    "entity_search": lambda a: _call("/entity/search", {"name": a["name"], **({"state": a["state"]} if a.get("state") else {})}),
    "entity_federal": lambda a: _call("/entity/federal", {"name": a["name"]}),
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


# --- MCP protocol handlers ---

async def handle_list_tools(request, *args):
    return types.ListToolsResult(tools=TOOLS)


async def handle_call_tool(request, *args):
    name = request.params.name
    args = request.params.arguments or {}

    handler = DISPATCH.get(name)
    if not handler:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=f"Unknown tool: {name}")],
            isError=True,
        )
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


server.add_request_handler("tools/list", types.ListToolsRequest, handle_list_tools)
server.add_request_handler("tools/call", types.CallToolRequest, handle_call_tool)


def get_streamable_app():
    """Get a Starlette app for mounting in FastAPI (remote HTTP transport)."""
    return server.streamable_http_app(streamable_http_path="/", host="0.0.0.0")
