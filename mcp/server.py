"""Fleet MCP Server — exposes all services as Model Context Protocol tools.

This lets AI agents on Claude, ChatGPT, and other MCP-compatible platforms
discover and use Fleet's data services natively.

Run standalone: python -m mcp.server
Or connect via stdio from a Claude/ChatGPT MCP client config.
"""

import json
import sys
import asyncio
from typing import Any

import httpx

FLEET_BASE = "http://127.0.0.1:8402"


async def call_fleet(path: str, params: dict = None) -> dict:
    """Call a Fleet endpoint and return the response."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{FLEET_BASE}{path}", params=params or {})
        return resp.json()


# --- Tool Definitions ---

TOOLS = [
    {
        "name": "crypto_price",
        "description": "Get current cryptocurrency price, 24h change, volume, and market cap. Supports BTC, ETH, SOL, and 100+ coins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Crypto symbol (e.g., btc, eth, sol)"},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "crypto_top",
        "description": "Get top cryptocurrencies ranked by market cap with prices and 24h changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Number of coins (default 20, max 100)", "default": 20},
            },
        },
    },
    {
        "name": "stock_price",
        "description": "Get current stock quote: price, day high/low, volume. Supports all US-listed stocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock ticker (e.g., AAPL, MSFT, TSLA)"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "weather",
        "description": "Get current weather conditions and 48-hour forecast for any location worldwide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lat": {"type": "number", "description": "Latitude"},
                "lon": {"type": "number", "description": "Longitude"},
            },
            "required": ["lat", "lon"],
        },
    },
    {
        "name": "weather_us",
        "description": "Get detailed US weather from the National Weather Service: current conditions from nearest station plus 7-day forecast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lat": {"type": "number", "description": "Latitude (US locations only)"},
                "lon": {"type": "number", "description": "Longitude (US locations only)"},
            },
            "required": ["lat", "lon"],
        },
    },
    {
        "name": "web_extract",
        "description": "Fetch a web page and extract its main content as clean markdown. Strips ads, navigation, and formatting noise.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to extract content from"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "web_search",
        "description": "Search the web and return structured results with titles, URLs, and descriptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "entity_search",
        "description": "Search for US business entities across state SOS databases (NY, PA, CT, CO, OR), SEC EDGAR, and NPPES healthcare providers. Returns entity name, type, status, formation date, registered agent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Business or entity name to search"},
                "state": {"type": "string", "description": "Two-letter state code (optional, searches all if omitted)"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "entity_federal",
        "description": "Look up federal registrations in SAM.gov: contractor status, set-aside certifications (HUBZone, 8(a), WOSB), NAICS codes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Business name"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "address_lookup",
        "description": "Look up property data for a US address (New England states: CT, MA, ME, NH, RI, VT). Returns property type, year built, assessed value, owner, occupancy, commercial use flag, fire protection grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "address": {"type": "string", "description": "Street address"},
                "state": {"type": "string", "description": "Two-letter state code (CT, MA, ME, NH, RI, VT)"},
            },
            "required": ["address", "state"],
        },
    },
    {
        "name": "address_enrich",
        "description": "Full address enrichment: returns property data, healthcare providers at the address, and business filings. Queries NE Provenance (6 states), 9.89M NPPES providers, 5 state SOS databases, and SEC EDGAR in parallel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "address": {"type": "string", "description": "Street address"},
                "city": {"type": "string", "description": "City name"},
                "state": {"type": "string", "description": "Two-letter state code"},
            },
            "required": ["address", "city", "state"],
        },
    },
    {
        "name": "provider_search",
        "description": "Search 9.89M US healthcare providers by name, NPI, location, or specialty. Instant local database lookup covering all 50 states. Data: CMS NPPES November 2026.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Provider or organization name"},
                "npi": {"type": "string", "description": "NPI number for exact lookup"},
                "state": {"type": "string", "description": "Two-letter state code"},
                "city": {"type": "string", "description": "City name"},
            },
        },
    },
    {
        "name": "provider_at_address",
        "description": "Find all healthcare providers registered at a specific address. Useful for verifying medical facilities or detecting multiple suppliers at one location.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "address": {"type": "string", "description": "Street address"},
                "city": {"type": "string", "description": "City"},
                "state": {"type": "string", "description": "Two-letter state code"},
            },
            "required": ["address", "city", "state"],
        },
    },
    {
        "name": "company_detail",
        "description": "Get SEC-registered company details: name, SIC code, tickers, addresses, incorporation state, and 20 most recent filings. Use CIK number from entity_search results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cik": {"type": "string", "description": "SEC CIK number (e.g., 320193 for Apple)"},
            },
            "required": ["cik"],
        },
    },
    {
        "name": "company_financials",
        "description": "Get key financial data for a public company from SEC XBRL filings: revenue, net income, total assets, liabilities, equity, cash, debt, shares outstanding, EPS. Latest annual figures.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cik": {"type": "string", "description": "SEC CIK number"},
            },
            "required": ["cik"],
        },
    },
    {
        "name": "market_search",
        "description": "Search prediction markets on Polymarket and Kalshi. Returns market question, current prices, volume, and liquidity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (e.g., 'election', 'bitcoin', 'fed rate')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "market_quote",
        "description": "Get current prediction market quote: best bid/ask, volume, and outcome prices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "market_id": {"type": "string", "description": "Market condition ID from market_search results"},
            },
            "required": ["market_id"],
        },
    },
    {
        "name": "chain_balance",
        "description": "Get native ETH balance for a blockchain address on Base, Ethereum, or Arbitrum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "address": {"type": "string", "description": "Wallet address (0x...)"},
                "chain": {"type": "string", "description": "Chain: base, ethereum, or arbitrum", "default": "base"},
            },
            "required": ["address"],
        },
    },
    {
        "name": "chain_gas",
        "description": "Get current gas price and base fee for Base, Ethereum, or Arbitrum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "string", "description": "Chain: base, ethereum, or arbitrum", "default": "base"},
            },
        },
    },
    {
        "name": "chain_tx",
        "description": "Get transaction details: sender, recipient, value, gas used, status (success/reverted).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tx_hash": {"type": "string", "description": "Transaction hash"},
                "chain": {"type": "string", "description": "Chain: base, ethereum, or arbitrum", "default": "base"},
            },
            "required": ["tx_hash"],
        },
    },
]

# --- Tool Dispatch ---

TOOL_ROUTES = {
    "crypto_price": lambda args: call_fleet(f"/price/crypto/{args['symbol']}"),
    "crypto_top": lambda args: call_fleet("/price/crypto", {"limit": args.get("limit", 20)}),
    "stock_price": lambda args: call_fleet(f"/price/stock/{args['ticker']}"),
    "weather": lambda args: call_fleet(f"/weather/{args['lat']},{args['lon']}"),
    "weather_us": lambda args: call_fleet(f"/weather-us/{args['lat']},{args['lon']}"),
    "web_extract": lambda args: call_fleet("/web/extract", {"url": args["url"]}),
    "web_search": lambda args: call_fleet("/web/search", {"q": args["query"]}),
    "entity_search": lambda args: call_fleet("/entity/search", {"name": args["name"], **({"state": args["state"]} if args.get("state") else {})}),
    "entity_federal": lambda args: call_fleet("/entity/federal", {"name": args["name"]}),
    "address_lookup": lambda args: call_fleet("/address/lookup", {"address": args["address"], "state": args["state"]}),
    "address_enrich": lambda args: call_fleet("/address/enrich", {"address": args["address"], "city": args["city"], "state": args["state"]}),
    "provider_search": lambda args: call_fleet("/provider/search", {k: v for k, v in args.items() if v}),
    "provider_at_address": lambda args: call_fleet("/provider/at-address", {"address": args["address"], "city": args["city"], "state": args["state"]}),
    "company_detail": lambda args: call_fleet(f"/company/{args['cik']}"),
    "company_financials": lambda args: call_fleet(f"/company/{args['cik']}/financials"),
    "market_search": lambda args: call_fleet("/market/search", {"q": args["query"]}),
    "market_quote": lambda args: call_fleet(f"/market/quote/{args['market_id']}"),
    "chain_balance": lambda args: call_fleet(f"/chain/balance/{args['address']}", {"chain": args.get("chain", "base")}),
    "chain_gas": lambda args: call_fleet("/chain/gas", {"chain": args.get("chain", "base")}),
    "chain_tx": lambda args: call_fleet(f"/chain/tx/{args['tx_hash']}", {"chain": args.get("chain", "base")}),
}


# --- MCP Protocol (JSON-RPC over stdio) ---

async def handle_request(request: dict) -> dict:
    """Handle a single MCP JSON-RPC request."""
    method = request.get("method", "")
    req_id = request.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "fleet",
                    "version": "0.1.0",
                },
            },
        }

    if method == "notifications/initialized":
        return None  # No response for notifications

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": TOOLS},
        }

    if method == "tools/call":
        tool_name = request.get("params", {}).get("name", "")
        arguments = request.get("params", {}).get("arguments", {})

        handler = TOOL_ROUTES.get(tool_name)
        if not handler:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}],
                    "isError": True,
                },
            }

        try:
            result = await handler(arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                },
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {e}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


async def main():
    """Run the MCP server over stdio."""
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await asyncio.get_event_loop().connect_read_pipe(lambda: protocol, sys.stdin)

    while True:
        line = await reader.readline()
        if not line:
            break

        line = line.decode("utf-8").strip()
        if not line:
            continue

        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue

        response = await handle_request(request)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(main())
