"""Fleet — Agent Payment Infrastructure. Main FastAPI application."""

import os
import re
import time
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.config import settings, is_service_enabled


import logging as _logging


class _DropQueryString(_logging.Filter):
    """Access log lines keep the path but never the query string: queries carry
    the names people screen, and the privacy page says they are not logged."""

    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            record.args = args[:2] + (args[2].split("?", 1)[0],) + args[3:]
        return True


_logging.getLogger("uvicorn.access").addFilter(_DropQueryString())
from core.metrics import metrics
from core.free_tier import FREE_CALLS_PER_DAY
from mcp_server.server import TOOLS as _MCP_TOOLS
from core.cache import cache_stats
from core.http_client import close_client
from core.x402_middleware import create_x402_middleware
from core.rate_limit import check_rate_limit, get_rate_limit_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup — also start MCP session manager
    print(f"Fleet starting on {settings.host}:{settings.port}")
    from core.screen_context import install_context_executor
    install_context_executor()  # matchers in worker threads see the request's declared subject
    from mcp_server.server import server as _mcp_srv
    async with _mcp_srv.session_manager.run():
        yield
    # Shutdown
    await close_client()
    print("Fleet shut down")


MONITOR_UA = "pdg-health-monitor"  # scripts/health_monitor.py sends this


def _yaml_floor(group: str | None = None, exclude: str | None = None) -> str:
    """Lowest per-call price in config/services.yaml for a group (or all groups but one).
    Used only for the OpenAPI description, which is built before routes exist;
    pages use core/endpoints_page.price_floors."""
    from core.config import load_services_config
    pricing = load_services_config()["pricing"]
    prices = [v for g, eps in pricing.items()
              if (group is None or g == group) and g != exclude
              for v in eps.values() if v]
    return f"${min(prices):g}"


app = FastAPI(
    title="Provenance Data Grid",
    description=(
        "Compliance screening and entity intelligence API for AI agents and developers. "
        "OFAC sanctions, OIG LEIE exclusions, FINRA BrokerCheck, FDA recalls, 9.89M healthcare "
        "providers, SEC filings, business entity search. US and UK sanctions lists, OIG, SAM.gov and state Medicaid exclusion lists in one API. "
        f"10 free calls/day, then compliance screening from {_yaml_floor('entity_verify')}/call, "
        f"other endpoints from {_yaml_floor(exclude='entity_verify')}/call. Hosted MCP server: https://pdg.neprovenance.com/mcp"
    ),
    version="0.1.0",
    contact={"name": "New England Provenance LLC", "email": "support@neprovenance.com", "url": "https://pdg.neprovenance.com"},
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    docs_url=None,  # custom /docs below adds a description and a crawlable link
    openapi_tags=[
        {"name": "intelligence", "description": "Cross-source entity intelligence with confidence scoring and signing. Premium tier."},
        {"name": "entity_verify", "description": "Business entity search, SEC filings, healthcare providers, sanctions screening."},
        {"name": "market_data", "description": "Crypto prices (single and multi-source verified), stocks, weather, news."},
        {"name": "chain_reads", "description": "Blockchain RPC: balances, gas prices, transaction details."},
        {"name": "prediction_markets", "description": "Prediction market search and quotes (Polymarket, Kalshi)."},
        {"name": "web_extract", "description": "Web page extraction to markdown and web search."},
        {"name": "system", "description": "Health, metrics, signing public key."},
    ],
)

# x402 payment middleware (uses CDP facilitator when key is configured)
_x402_mw = create_x402_middleware()


@app.middleware("http")
async def x402_payment(request: Request, call_next):
    return await _x402_mw(request, call_next)


# --- Template placeholder & bad-path guard ---
# MCP directory crawlers send literal :symbol, {cik}, %3Avar1 etc.
# Catch these early so they never hit upstream APIs or cause 500s.

_PLACEHOLDER_RE = re.compile(r"(?:^|/)(?::|%3[Aa])(\w+)")
_BRACES_RE = re.compile(r"(?:^|/)(?:\{|%7[Bb])(\w+)(?:\}|%7[Dd])")

# Correct usage examples for each route prefix
_ROUTE_EXAMPLES = {
    "price/crypto": {"path": "/price/crypto/btc", "description": "Crypto price by symbol", "params": "symbol (e.g. btc, eth, sol)"},
    "price/verified/crypto": {"path": "/price/verified/crypto/btc", "description": "Verified crypto price (3-source)", "params": "symbol (e.g. btc, eth)"},
    "price/stock": {"path": "/price/stock/AAPL", "description": "Stock quote by ticker", "params": "ticker (e.g. AAPL, MSFT, GOOGL)"},
    "weather": {"path": "/weather/42.36,-71.06", "description": "Weather by lat,lon", "params": "coordinates as lat,lon (e.g. 42.36,-71.06)"},
    "weather-us": {"path": "/weather-us/42.36,-71.06", "description": "US weather (NWS) by lat,lon", "params": "coordinates as lat,lon (e.g. 42.36,-71.06)"},
    "company": {"path": "/company/320193", "description": "SEC company by CIK number", "params": "CIK number (e.g. 320193 for Apple)"},
    "chain/balance": {"path": "/chain/balance/0x742d35Cc6634C0532925a3b844Bc9e7595f2bD18", "description": "Wallet balance", "params": "0x address (40 hex chars)"},
    "chain/tx": {"path": "/chain/tx/0x1234...abcd", "description": "Transaction lookup", "params": "0x tx hash (64 hex chars)"},
    "market/quote": {"path": "/market/quote/12345", "description": "Prediction market quote", "params": "market_id (numeric or alphanumeric)"},
    "news": {"path": "/news/search?q=bitcoin", "description": "News search", "note": "Use /news/search?q=... or /news/headlines?topic=BUSINESS"},
    "provider": {"path": "/provider/search?name=smith", "description": "Healthcare provider search", "note": "Use /provider/search?name=... or /provider/at-address?address=...&city=...&state=..."},
    "intelligence": {"path": "/intelligence/entity?name=Acme+Corp", "description": "Entity intelligence report", "note": "Use /intelligence/entity?name=..."},
    "sanctions": {"path": "/sanctions/screen?name=Acme+Corp&subject=organization", "description": "OFAC sanctions screening"},
    "entity": {"path": "/entity/search?name=Acme+Corp", "description": "Business entity search"},
    "compliance": {"path": "/compliance/screen?name=Acme+Corp&subject=organization", "description": "Compound compliance check"},
    "broker": {"path": "/broker/search?name=Smith&subject=organization", "description": "FINRA BrokerCheck search"},
    "recall": {"path": "/recall/search?type=drug&query=pfizer", "description": "FDA recall search"},
    "web": {"path": "/web/extract?url=https://example.com", "description": "Web extract or search"},
    "chain/gas": {"path": "/chain/gas", "description": "Current gas price"},
    "market/search": {"path": "/market/search?q=election", "description": "Prediction market search"},
}


def _find_route_example(path: str) -> dict | None:
    """Find the best matching route example for a path."""
    clean = path.strip("/")
    # Try progressively shorter prefixes
    parts = clean.split("/")
    for length in range(min(len(parts), 3), 0, -1):
        key = "/".join(parts[:length])
        if key in _ROUTE_EXAMPLES:
            return _ROUTE_EXAMPLES[key]
    return None


# --- Mount service routers ---

if is_service_enabled("market_data"):
    from services.market_data.router import router as market_data_router
    app.include_router(market_data_router)

if is_service_enabled("web_extract"):
    from services.web_extract.router import router as web_extract_router
    app.include_router(web_extract_router)

if is_service_enabled("chain_reads"):
    from services.chain_reads.router import router as chain_reads_router
    app.include_router(chain_reads_router)

if is_service_enabled("entity_verify"):
    from services.entity_verify.router import router as entity_verify_router
    app.include_router(entity_verify_router)

if is_service_enabled("prediction_markets"):
    from services.prediction_markets.router import router as prediction_markets_router
    app.include_router(prediction_markets_router)

# Billing (always enabled)
from services.billing.router import router as billing_router
app.include_router(billing_router)
from services.screening.router import router as screening_router
app.include_router(screening_router)
from services.employment.router import router as employment_router
app.include_router(employment_router)  # FCRA employment screening (CRA service), /employment and /consumer



# --- /pricing endpoint (crawlers expect this) ---

@app.get("/pricing", include_in_schema=False)
async def pricing():
    """Pricing info — crawlers hit this expecting a pricing page."""
    from core.config import get_pricing
    return {
        "name": "Provenance Data Grid",
        "pricing_model": "pay-per-call",
        "free_tier": {
            "calls_per_day": 100,
            "per_ip_per_endpoint_group": True,
            "no_auth_required": True,
        },
        "instant_trial": {
            "description": "Get 100 free credits instantly (most calls use 1), no email, no signup",
            "method": "POST",
            "url": "https://pdg.neprovenance.com/billing/trial/instant",
            "body": None,
        },
        "plans": {
            "starter": {"credits": 1000, "price": "$5", "per_call": "$0.005"},
            "growth": {"credits": 10000, "price": "$40", "per_call": "$0.004"},
            "scale": {"credits": 100000, "price": "$300", "per_call": "$0.003"},
        },
        "purchase_url": "https://pdg.neprovenance.com/billing/plans",
        "x402": {
            "description": "On-chain USDC payments per call (for crypto-native agents)",
            "network": "Base (eip155:8453)",
            "asset": "USDC",
        },
        "endpoints": {
            "compliance": {
                "/sanctions/screen": {"price": get_pricing("entity_verify", "sanctions"), "description": "OFAC SDN screening (OFAC SDN + Consolidated, BIS and State export lists, with aliases)"},
                "/compliance/screen": {"price": get_pricing("entity_verify", "compliance"), "description": "OFAC + LEIE exclusions"},
                "/broker/search": {"price": 0, "description": "FINRA BrokerCheck search (no charge)"},
                "/recall/search": {"price": get_pricing("entity_verify", "recall"), "description": "FDA drug/device recalls"},
                "/provider/search": {"price": get_pricing("entity_verify", "provider"), "description": "9.89M healthcare providers"},
                "/company/{cik}": {"price": get_pricing("entity_verify", "search"), "description": "SEC company details"},
                "/company/{cik}/financials": {"price": get_pricing("entity_verify", "officers"), "description": "SEC financials (XBRL)"},
                "/intelligence/entity": {"price": get_pricing("entity_verify", "intelligence"), "description": "Cross-source entity intelligence"},
            },
            "market_data": {
                "/price/crypto/{symbol}": {"price": get_pricing("market_data", "crypto"), "description": "Crypto price"},
                "/price/stock/{ticker}": {"price": get_pricing("market_data", "stock"), "description": "Stock quote"},
                "/weather/{lat,lon}": {"price": get_pricing("market_data", "weather"), "description": "Weather + 48h forecast"},
                "/chain/gas": {"price": get_pricing("chain_reads", "gas"), "description": "Gas price"},
            },
        },
        "docs": "https://pdg.neprovenance.com/docs",
    }


# --- Trust page + static assets ---

STATIC_DIR = Path(__file__).parent / "static"

# Serve static assets (favicon, og-image, apple-touch-icon)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Mount MCP server at /mcp
# streamable_http_path="/" means the MCP handler is at / inside the sub-app
# Mount at /mcp maps it to /mcp/
# Middleware below rewrites /mcp → /mcp/ to avoid 307 redirect through Cloudflare
from mcp_server.server import get_streamable_app as _get_mcp_app
from starlette.routing import Mount
app.router.routes.append(Mount("/mcp", app=_get_mcp_app()))


@app.middleware("http")
async def rewrite_mcp_path(request: Request, call_next):
    """Rewrite /mcp to /mcp/ to avoid 307 redirect that breaks behind Cloudflare."""
    if request.url.path == "/mcp":
        request.scope["path"] = "/mcp/"
    return await call_next(request)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    from fastapi.responses import FileResponse
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(content="""\
User-agent: *
Allow: /
Allow: /openapi.json
Allow: /llms.txt
Allow: /.well-known/

Disallow: /metrics
Disallow: /dashboard

Sitemap: https://pdg.neprovenance.com/sitemap.xml
""")


@app.get("/docs", include_in_schema=False)
async def swagger_docs():
    """Swagger UI plus a description and a no-JS link, so crawlers see content."""
    from fastapi.openapi.docs import get_swagger_ui_html
    page = get_swagger_ui_html(openapi_url=app.openapi_url, title="Interactive API docs — Provenance Data Grid")
    html_doc = page.body.decode()
    head_extra = (
        '<meta name="description" content="Interactive Swagger docs for the Provenance Data Grid API: '
        'OFAC sanctions, OIG LEIE, FINRA BrokerCheck, FDA recalls, NPPES providers, SEC EDGAR.">'
        '<link rel="canonical" href="https://pdg.neprovenance.com/docs">'
    )
    body_extra = (
        '<noscript><p>This page needs JavaScript. A plain-HTML reference for every endpoint is at '
        '<a href="/endpoints">/endpoints</a>; the OpenAPI spec is at <a href="/openapi.json">/openapi.json</a>.</p></noscript>'
        '<p style="font-family:system-ui;margin:12px 20px">Plain-HTML reference: <a href="/endpoints">all endpoints with prices</a>'
        ' &middot; <a href="/">home</a> &middot; <a href="/llms.txt">llms.txt</a></p>'
    )
    html_doc = html_doc.replace("</head>", head_extra + "</head>", 1).replace("<body>", "<body>" + body_extra, 1)
    return HTMLResponse(content=html_doc)


# Human-facing HTML pages only. Add a page here when one is added to the site.
SITEMAP_PATHS = ["/", "/screen", "/endpoints", "/methodology", "/docs", "/billing/plans", "/support", "/privacy", "/terms",
                 "/consumer"]  # add "/employment" once the service is open (FCRA_DATA_KEY and CRA_PHONE set)

_endpoints_html = None


@app.get("/endpoints", include_in_schema=False, response_class=HTMLResponse)
async def endpoints_page():
    """Crawlable endpoint reference generated from the OpenAPI spec and price table."""
    global _endpoints_html
    if _endpoints_html is None:
        from core.endpoints_page import build_endpoints_html
        _endpoints_html = build_endpoints_html(app.openapi())
    return HTMLResponse(content=_endpoints_html)


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml():
    from fastapi.responses import Response
    base = "https://pdg.neprovenance.com"
    urls = "".join(f"  <url><loc>{base}{p}</loc></url>\n" for p in SITEMAP_PATHS)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           f"{urls}</urlset>\n")
    return Response(content=xml, media_type="application/xml")


@app.get("/.well-known/agent-card.json", include_in_schema=False)
async def agent_card():
    return {
        "name": "Provenance Data Grid",
        "description": "Compliance screening and entity intelligence API. US sanctions and export lists (OFAC, BIS, State), OIG LEIE, FINRA BrokerCheck, FDA recalls, 9.89M NPI providers, SEC EDGAR, 5 state SOS databases. 10 free calls/day, then from $0.005/call. Get instant access: POST /billing/trial/instant.",
        "url": "https://pdg.neprovenance.com",
        "provider": {
            "organization": "New England Provenance LLC",
            "url": "https://neprovenance.com",
        },
        "version": "0.3.0",
        "protocol": "a2a",
        "skills": [
            {
                "id": "sanctions-screen",
                "name": "OFAC Sanctions Screening",
                "description": "Screen a person or entity against US sanctions and export lists: OFAC SDN and Consolidated, BIS Entity List, Denied Persons, Unverified and Military End User, State ITAR debarred and nonproliferation. Aliases included. Lists are checked for updates every 6 hours; each result shows the list date.",
                "inputModes": ["text/plain", "application/json"],
                "outputModes": ["application/json"],
            },
            {
                "id": "compliance-screen",
                "name": "Compound Compliance Screen",
                "description": "Screen against OFAC + OIG LEIE in one call. Returns CLEAR/FLAGGED per source.",
                "inputModes": ["text/plain", "application/json"],
                "outputModes": ["application/json"],
            },
            {
                "id": "vendor-check",
                "name": "Vendor Compliance Check",
                "description": "Full vendor due diligence: OFAC + LEIE + state SOS. Returns risk tier.",
                "inputModes": ["application/json"],
                "outputModes": ["application/json"],
            },
            {
                "id": "provider-verify",
                "name": "Healthcare Provider Verification",
                "description": "NPI lookup + LEIE exclusion check in one call.",
                "inputModes": ["application/json"],
                "outputModes": ["application/json"],
            },
            {
                "id": "broker-search",
                "name": "FINRA Broker Search",
                "description": "Search brokers and firms with disciplinary history.",
                "inputModes": ["text/plain", "application/json"],
                "outputModes": ["application/json"],
            },
            {
                "id": "entity-search",
                "name": "Business Entity Search",
                "description": "Search across SEC, NPPES, and 5 state SOS databases.",
                "inputModes": ["text/plain", "application/json"],
                "outputModes": ["application/json"],
            },
        ],
        "authentication": {
            "schemes": ["api-key", "x402"],
            "instant_access": {
                "description": "Get a free API key instantly — no email, no signup",
                "method": "POST",
                "url": "https://pdg.neprovenance.com/billing/trial/instant",
                "body": None,
                "returns": "JSON with 'api_key' field (100 free credits)",
                "then": "Include 'X-API-Key: <api_key>' header on all requests",
            },
            "api_key": {
                "header": "X-API-Key",
                "format": "pdg_*",
                "purchase": "https://pdg.neprovenance.com/billing/plans",
            },
            "x402": {
                "network": "eip155:8453",
                "asset": "USDC",
                "facilitator": "https://api.cdp.coinbase.com/platform/v2/x402",
            },
        },
        "capabilities": {
            "free_tier": {"calls_per_day": FREE_CALLS_PER_DAY, "no_auth_required": True},
            "pricing": {"model": "per-call", "range": _price_range()},
        },
        "documentationUrl": "https://pdg.neprovenance.com/docs",
        "openApiUrl": "https://pdg.neprovenance.com/openapi.json",
        "llmsTxtUrl": "https://pdg.neprovenance.com/llms.txt",
        "mcpServerUrl": "https://pdg.neprovenance.com/mcp",
        "ardUrl": "https://pdg.neprovenance.com/.well-known/ard.json",
        "contactEmail": "support@neprovenance.com",
    }


@app.get("/.well-known/openai-apps-challenge", include_in_schema=False)
async def openai_apps_challenge():
    """OpenAI Plugin Directory domain verification challenge."""
    from fastapi.responses import PlainTextResponse
    # Set this value from the OpenAI portal during plugin submission
    token = os.environ.get("OPENAI_APPS_CHALLENGE", "pending-verification")
    return PlainTextResponse(content=token)


@app.get("/screen", include_in_schema=False, response_class=HTMLResponse)
async def screen_page():
    return HTMLResponse(content=(STATIC_DIR / "screen.html").read_text())


@app.get("/methodology", include_in_schema=False, response_class=HTMLResponse)
async def methodology():
    from core.methodology_page import build_methodology_html
    return HTMLResponse(content=build_methodology_html())


@app.get("/privacy", include_in_schema=False, response_class=HTMLResponse)
async def privacy_policy():
    return HTMLResponse(content="""\
<!DOCTYPE html><html><head><title>Privacy Policy — Provenance Data Grid</title>
<meta name="description" content="Privacy policy for Provenance Data Grid, a compliance and entity data API for AI agents."><link rel="canonical" href="https://pdg.neprovenance.com/privacy">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui;max-width:700px;margin:40px auto;padding:0 20px;color:#333;line-height:1.6}h1{font-size:24px}h2{font-size:18px;margin-top:30px}</style></head><body>
<h1>Privacy Policy</h1>
<p><strong>Provenance Data Grid</strong> (operated by New England Provenance LLC)<br>Effective: December 7, 2026. Updated: December 24, 2026 (screening data); December 27, 2026 (what we store for API keys and IP addresses); December 27, 2026 (employment screening service).</p>

<h2>What We Collect</h2>
<p>We collect only what is necessary to provide and bill for our API services:</p>
<ul>
<li><strong>API requests:</strong> We log the endpoint called, timestamp, response code, user agent, and client IP address (for rate limiting and abuse prevention). Our per-call log keeps the IP address only as a salted hash; server logs may keep the address itself. We do not log query parameters or request bodies.</li>
<li><strong>API keys:</strong> If you create or buy an API key, we store the key, a hash of it used to check requests, the creation date and the credit balance. We keep the key itself so we can show it to you again: on the confirmation page after a purchase, and when a free trial key issued to your IP address is offered again. Email is stored only if you provide it (for a trial key or a purchase).</li>
<li><strong>Names you screen:</strong> Names, NPIs and references you send to a screening endpoint (including a list sent to <code>/screen/batch</code> or the <a href="/screen">Screen a list</a> page) are used only to run that screening and return the result in the same response. We do not store them. (The employment screening service is different; see below.)</li>
<li><strong>Employment screening service:</strong> For the employer's account we keep the business name, organization NPI, address, contact name, email and phone, the certifications given and how the account was verified. For each person an employer screens we keep the identifiers the employer sent (name, date of birth, NPI, license number, the employer's reference) and the report, encrypted, for five years. The law requires this: so we can tell a person who received a report about them and reinvestigate a dispute (15 U.S.C. 1681g, 1681i). Requests and disputes from screened people are kept the same way. We use this information for nothing else. See <a href="/consumer">your rights</a>.</li>
<li><strong>Payment data:</strong> Stripe handles all credit card processing. We do not store card numbers. For x402 payments, the blockchain transaction is public by nature.</li>
</ul>

<h2>What We Don't Collect</h2>
<ul>
<li>We do not track users across websites</li>
<li>We do not use cookies (except a session cookie for the owner dashboard)</li>
<li>We do not sell personal data, and we share it with no one except as the employment screening service requires: a report goes only to the verified employer who ordered it, and to the person it is about</li>
<li>We do not use analytics or advertising trackers</li>
</ul>

<h2>Data Sources</h2>
<p>All data served by this API comes from public government sources (OFAC, OIG, FINRA, FDA, SEC, state SOS databases, CMS NPPES). We aggregate and normalize this public data — we do not create or modify it.</p>

<h2>Data Retention</h2>
<p>API call logs are retained for 90 days for operational purposes. API keys are retained until revoked. No query content is retained, except employment screening reports and consumer requests, kept encrypted for five years and then deleted.</p>

<h2>Contact</h2>
<p>For privacy questions: <a href="mailto:support@neprovenance.com">support@neprovenance.com</a></p>
</body></html>""")


@app.get("/terms", include_in_schema=False, response_class=HTMLResponse)
async def terms_of_service():
    return HTMLResponse(content="""\
<!DOCTYPE html><html><head><title>Terms of Service — Provenance Data Grid</title>
<meta name="description" content="Terms of service for Provenance Data Grid, a screening-grade compliance and entity data API."><link rel="canonical" href="https://pdg.neprovenance.com/terms">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui;max-width:700px;margin:40px auto;padding:0 20px;color:#333;line-height:1.6}h1{font-size:24px}h2{font-size:18px;margin-top:30px}</style></head><body>
<h1>Terms of Service</h1>
<p><strong>Provenance Data Grid</strong> (operated by New England Provenance LLC)<br>Effective: December 7, 2026. Updated: December 27, 2026 (permitted purposes, screening of individuals, employment screening service, accuracy, governing law).</p>

<h2>Service</h2>
<p>Provenance Data Grid ("PDG") provides API and web access to aggregated public government data: sanctions, export and exclusion lists, healthcare provider records, SEC filings, business registries and other public sources. The service is for businesses and developers. By using it you accept these terms; if you use it for an organization, you accept them on its behalf.</p>

<h2>Permitted purposes: the API and list screening are not consumer reports</h2>
<p>Except for the employment screening service described below, PDG's results are not consumer reports under the Fair Credit Reporting Act (15 U.S.C. 1681 et seq.) or similar state laws, and New England Provenance LLC does not provide them as a consumer reporting agency. You may not use any other part of the service, or any result from it, in whole or in part, as a factor in deciding a person's eligibility for:</p>
<ul>
<li>employment, including hiring, promotion, reassignment or retention of employees, and engaging independent contractors or volunteers;</li>
<li>credit, insurance, housing or tenancy;</li>
<li>a license or other government benefit;</li>
<li>any other purpose listed in 15 U.S.C. 1681b, including a business transaction initiated by a consumer.</li>
</ul>
<p>Screening of businesses and organizations (for example vendor and supplier due diligence), sanctions and export-control compliance that is not one of the purposes above, and research are permitted. Requests that can concern a named person must say whether the subject is an organization or a person. Screening a person requires an API key bought with a credit pack, a stated purpose (sanctions and export-control compliance, or research) and your certification, each time, that the purpose is not one listed above. We may ask how you use results, and we will suspend access where we believe the service is being used for a prohibited purpose.</p>

<h2>Employment screening service (consumer reports)</h2>
<p>Screening of job applicants, employees and contractors is offered only through the employment screening service at <a href="/employment">/employment</a>, for which New England Provenance LLC acts as a consumer reporting agency under the Fair Credit Reporting Act. To use it you must hold an account we have verified (including a call to your organization at its listed number), renew your certifications every year, and give, at sign-up and with every order, the certifications the Act requires: that you will use reports only for employment purposes; that before each request you gave the person a stand-alone written disclosure and obtained their written authorization; that you will follow 15 U.S.C. 1681b(b)(3) and 1681m before and after any adverse action; that you will not use the information in violation of equal employment opportunity laws; and that you will keep reports confidential and not resell or share them. You confirm you have received the Notice to Users of Consumer Reports and the Summary of Consumer Rights. The service is not offered to employers located in Maine or California, or for positions located there. We keep a record of each report for five years so that we can answer the screened person's requests and disputes, and we will correct or delete information that is inaccurate, incomplete or cannot be verified. We may suspend an account that does not meet these terms.</p>

<h2>Accuracy and limits</h2>
<p>For the API and list screening: results are screening-grade, not a certification of compliance, and not legal advice. Names are matched approximately: a "potential match" may be a different person or organization, and a person or organization on a list can be missed (for example under a different name or spelling). Only the lists shown on the <a href="/methodology">methodology page</a> are checked, each as of the date shown there; lists we do not hold, including some state lists, are not checked. Confirm any result on the official source before acting on it. Do not use results as the sole basis for a regulatory compliance decision (for example under BSA/AML rules).</p>

<h2>Acceptable use</h2>
<ul>
<li>Do not use the service to harass, stalk or harm anyone.</li>
<li>Do not attempt to circumvent rate limits, billing or access controls.</li>
<li>Do not resell raw responses as your own data product, or build a service that simply proxies ours.</li>
</ul>

<h2>Pricing and billing</h2>
<p>Free tier: 10 calls a day per IP address across all endpoints. Paid access is by prepaid credit packs (non-refundable; credits do not expire) or per-call x402 payments (final). Prices may change with 30 days' notice on this site.</p>

<h2>Availability</h2>
<p>We aim for high availability but do not guarantee it. We may serve cached data when an upstream source is unavailable, and responses say so. We may change or discontinue endpoints with reasonable notice.</p>

<h2>No warranty</h2>
<p>The service and all data are provided "as is" and "as available", without warranties of any kind, express or implied, including accuracy, completeness, timeliness, merchantability and fitness for a particular purpose, to the extent the law allows.</p>

<h2>Limitation of liability</h2>
<p>New England Provenance LLC is not liable for indirect, incidental, special or consequential damages, or for lost profits, arising from use of the service. Its total liability for any claim is limited to the amount you paid for the service in the 12 months before the claim.</p>

<h2>Indemnity</h2>
<p>You will indemnify New England Provenance LLC against claims, losses and costs arising from your use of the service in breach of these terms, including any use for a purpose prohibited above.</p>

<h2>Governing law</h2>
<p>These terms are governed by the laws of the State of New Hampshire, without regard to its conflict-of-laws rules. Any dispute will be brought in the state courts located in Rockingham County, New Hampshire, or the United States District Court for the District of New Hampshire, and you consent to their jurisdiction.</p>

<h2>Changes</h2>
<p>We may update these terms by posting a new version here with its date. Continued use after an update means you accept it.</p>

<h2>Contact</h2>
<p>Questions: <a href="mailto:support@neprovenance.com">support@neprovenance.com</a></p>
</body></html>""")


@app.get("/support", include_in_schema=False, response_class=HTMLResponse)
async def support_page():
    return HTMLResponse(content="""\
<!DOCTYPE html><html><head><title>Support — Provenance Data Grid</title>
<meta name="description" content="Support and contact for Provenance Data Grid, a compliance and entity data API for AI agents."><link rel="canonical" href="https://pdg.neprovenance.com/support">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui;max-width:700px;margin:40px auto;padding:0 20px;color:#333;line-height:1.6}h1{font-size:24px}h2{font-size:18px;margin-top:30px}a{color:#2563eb}</style></head><body>
<h1>Support</h1>
<p><strong>Provenance Data Grid</strong> — Compliance screening API for AI agents</p>

<h2>Contact</h2>
<p>Email: <a href="mailto:support@neprovenance.com">support@neprovenance.com</a></p>

<h2>Documentation</h2>
<ul>
<li><a href="/docs">Interactive API Docs</a></li>
<li><a href="/openapi.json">OpenAPI Specification</a></li>
<li><a href="/llms.txt">Agent-readable documentation (llms.txt)</a></li>
<li><a href="/pricing">Pricing</a></li>
</ul>

<h2>Quick Start</h2>
<p>Get 100 free credits instantly (most calls use 1), no signup needed:</p>
<pre>curl -X POST https://pdg.neprovenance.com/billing/trial/instant</pre>
<p>Use the returned API key as a header on all requests:</p>
<pre>curl -H "X-API-Key: pdg_your_key" "https://pdg.neprovenance.com/sanctions/screen?name=Acme+Corp&subject=organization"</pre>

<h2>MCP Server</h2>
<p>Connect to the hosted server: <code>https://pdg.neprovenance.com/mcp</code> (streamable HTTP; send your key as the <code>X-API-Key</code> header).</p>

<h2>Status</h2>
<p>Check service health: <a href="/health">/health</a></p>
</body></html>""")


@app.get("/.well-known/ard.json", include_in_schema=False)
async def ard_json():
    """Agentic Resource Discovery (ARD) manifest — Google-backed spec for agent discovery."""
    from core.endpoints_page import count_endpoints
    n_endpoints = count_endpoints(app.openapi())
    return {
        "specVersion": "1.0",
        "host": {
            "displayName": "Provenance Data Grid",
            "identifier": "urn:air:pdg.neprovenance.com:api:compliance",
            "url": "https://pdg.neprovenance.com",
            "contactEmail": "support@neprovenance.com",
        },
        "entries": [
            {
                "identifier": "urn:air:pdg.neprovenance.com:mcp:compliance",
                "displayName": "PDG Compliance & Entity MCP Server",
                "type": "application/mcp+json",
                "url": "https://pdg.neprovenance.com/mcp",
                "description": "OFAC sanctions screening, OIG LEIE exclusion checks, FINRA broker verification, FDA recall search, NPI provider lookup, SEC company data, compound compliance screening — 25 tools via MCP. 10 free calls/day, then $0.005/call.",
                "capabilities": ["SanctionsScreen", "ComplianceScreen", "BrokerSearch", "RecallSearch", "ProviderLookup", "CompanyLookup", "EntitySearch", "VendorCheck"],
                "representativeQueries": [
                    "screen this person against OFAC sanctions",
                    "is this doctor excluded from federal healthcare programs",
                    "check if this broker has FINRA disclosures",
                    "search FDA drug recalls for metformin",
                    "look up NPI for a provider in Boston",
                    "run a full compliance check on this vendor",
                    "get SEC financials for Apple",
                    "search for a business entity in New York"
                ],
                "tags": ["compliance", "sanctions", "healthcare", "finra", "ofac", "entity-verification", "screening", "kyc", "aml"]
            },
            {
                "identifier": "urn:air:pdg.neprovenance.com:api:rest",
                "displayName": "PDG REST API",
                "type": "application/openapi+json",
                "url": "https://pdg.neprovenance.com/openapi.json",
                "description": f"REST API for compliance screening, entity verification, market data, weather, news, and web extraction. {n_endpoints} endpoints, priced per call; {FREE_CALLS_PER_DAY} free calls a day per IP.",
                "tags": ["api", "compliance", "data", "market-data"]
            }
        ]
    }


@app.get("/.well-known/jwks.json", include_in_schema=False)
async def jwks_endpoint():
    """JWKS endpoint for AWS Marketplace quote verification."""
    from core.config import settings
    if not settings.aws_quote_signing_key:
        return {"keys": []}
    try:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        import base64
        key = load_pem_private_key(settings.aws_quote_signing_key.encode(), password=None)
        numbers = key.public_key().public_numbers()
        x_bytes = numbers.x.to_bytes(32, 'big')
        y_bytes = numbers.y.to_bytes(32, 'big')
        def b64url(data):
            return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
        return {
            "keys": [{
                "kty": "EC",
                "crv": "P-256",
                "x": b64url(x_bytes),
                "y": b64url(y_bytes),
                "kid": settings.aws_quote_signing_kid,
                "use": "sig",
                "alg": "ES256",
            }]
        }
    except Exception as e:
        return {"keys": [], "error": str(e)}


@app.get("/.well-known/mcp.json", include_in_schema=False)
async def mcp_server_card():
    """MCP Server Card (v2.1) — describes MCP server capabilities for autonomous discovery."""
    return {
        "name": "provenance-data-grid",
        "displayName": "Provenance Data Grid",
        "description": "Compliance screening and entity intelligence for AI agents. US sanctions and export lists (OFAC, BIS, State), OIG LEIE exclusions, FINRA BrokerCheck, FDA recalls, 9.89M healthcare providers, SEC EDGAR, 5 state SOS databases. 25 MCP tools. 10 free calls/day.",
        "version": "0.2.3",  # pdg-mcp release on PyPI; scripts/publish_mcp.sh updates it
        "transport": ["streamable-http"],
        "url": "https://pdg.neprovenance.com/mcp",
        "authentication": {
            "type": "api-key",
            "header": "X-API-Key",
            "instructions": "POST https://pdg.neprovenance.com/billing/trial/instant for 100 free credits (no signup). Or set PDG_API_KEY env var.",
        },
        "pricing": {
            "model": "per-call",
            "currency": "USD",
            "free_tier": f"{FREE_CALLS_PER_DAY} calls/day per IP, all endpoints",
            "range": _price_range(),
        },
        "tools_count": len(_MCP_TOOLS),
        "categories": ["compliance", "entity-verification", "market-data", "web-extraction"],
        "publisher": {
            "name": "New England Provenance LLC",
            "url": "https://neprovenance.com",
            "email": "support@neprovenance.com",
        },
        "links": {
            "documentation": "https://pdg.neprovenance.com/docs",
            "openapi": "https://pdg.neprovenance.com/openapi.json",
            "pricing": "https://pdg.neprovenance.com/pricing",
            "pypi": "https://pypi.org/project/pdg-mcp/",
            "github": "https://github.com/Lukes444/provenance-data-grid",
        }
    }


def _floors() -> dict:
    """Starting prices, computed from the live price table (core/endpoints_page.price_floors)."""
    from core.endpoints_page import price_floors
    return price_floors(app.openapi())


def _price_range() -> str:
    f = _floors()
    return f"{f['any_from']}-{f['any_to']}"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def trust_page():
    index = STATIC_DIR / "index.html"
    if index.exists():
        f = _floors()
        page = (index.read_text()
                .replace("{{COMPLIANCE_FROM}}", f["compliance_from"])
                .replace("{{OTHER_FROM}}", f["other_from"])
                .replace("{{ANY_FROM}}", f["any_from"]))
        return HTMLResponse(content=page)
    return HTMLResponse(content="<h1>Fleet Data Services</h1><p><a href='/docs'>API Docs</a></p>")


# --- Discovery files ---

@app.get("/llms.txt", include_in_schema=False)
async def llms_txt():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(content="""\
# Last updated: 2026-12-27

# Provenance Data Grid

> Compliance screening and entity intelligence API for AI agents. Government screening data in one API: US sanctions and export lists (OFAC, BIS, State), the UK Sanctions List, OIG LEIE, SAM.gov and state Medicaid exclusion lists, FINRA BrokerCheck, FDA recalls and state business registries, plus 9.89M healthcare providers and SEC EDGAR — all in one API. Compliance screening from {{COMPLIANCE_FROM}}/call, other endpoints from {{OTHER_FROM}}/call; 10 free calls/day, no signup needed. The alternative is an enterprise tool on an annual contract or searching separate government websites by hand.

## Quick Start

1. POST https://pdg.neprovenance.com/billing/trial/instant (no body, no headers)
2. Get the "api_key" from the JSON response
3. Add header "X-API-Key: <key>" to any endpoint below

100 free credits (most calls use 1). No email, no signup, no credit card.

## When to Use This API

Use Provenance Data Grid when you need to:
- Screen a person or company against OFAC sanctions or LEIE exclusions
- Run a compliance check before onboarding a vendor or partner
- Verify a healthcare provider's NPI and check for exclusions
- Look up a broker's FINRA disciplinary history
- Search FDA drug or device recalls
- Get SEC company details or financials
- Check if a business is registered with a state Secretary of State

Not for FCRA purposes: the API's results are not consumer reports. Do not use them as a factor in a person's employment (hiring, retention, contractors), credit, insurance, housing or licensing. Screening endpoints need subject=organization or subject=person; a person needs a paid API key, purpose=sanctions_export_compliance|research and certify_not_fcra=true. Employment screening of people is a separate FCRA service for verified employers: https://pdg.neprovenance.com/employment. See https://pdg.neprovenance.com/terms

## Compliance Endpoints (the core value)

- [OFAC Sanctions Screen](https://pdg.neprovenance.com/endpoints#get-sanctions-screen) — GET /sanctions/screen?name=<name>&subject=organization — OFAC, BIS and State Department lists with aliases, checked for updates every 6 hours. $0.005
- [Compound Compliance Screen](https://pdg.neprovenance.com/endpoints#get-compliance-screen) — GET /compliance/screen?name=<name>&subject=organization — US sanctions and export lists, UK list, OIG LEIE, SAM.gov and state Medicaid exclusion lists in one call. $0.015
- [List Screening](https://pdg.neprovenance.com/endpoints#post-screen-batch) — POST /screen/batch with {"people": [{"name": "...", "npi": "..."}], "format": "json" or "pdf", "purpose": "vendor_due_diligence" | "sanctions_export_compliance" | "research", "certify_not_fcra": true} — up to 100 names against every list (US sanctions and export lists, UK, OIG LEIE, SAM.gov and state lists as loaded), with each list's date; PDF screening record. 3 credits per person, API key required. Nothing sent is stored.
- [Vendor Compliance Check](https://pdg.neprovenance.com/endpoints#get-workflow-vendor-check) — GET /workflow/vendor-check?name=<name>&subject=organization — OFAC + LEIE + state SOS. Returns risk tier. $0.03
- [FINRA Broker Search](https://pdg.neprovenance.com/endpoints#get-broker-search) — GET /broker/search?name=<name>&subject=organization — FINRA BrokerCheck brokers and firms, disclosure history. No charge.
- [FDA Recall Search](https://pdg.neprovenance.com/endpoints#get-recall-search) — GET /recall/search?type=drug&query=<query> — drug, device recalls. $0.005
- [Provider Search](https://pdg.neprovenance.com/endpoints#get-provider-search) — GET /provider/search?name=<name> — 9.89M NPI records. $0.005
- [Provider Verify](https://pdg.neprovenance.com/endpoints#get-workflow-provider-verify) — GET /workflow/provider-verify?npi=<npi>&subject=organization|person — NPI lookup plus OIG LEIE, SAM.gov, state Medicaid and CMS revocation checks by NPI and name. $0.02
- [SEC Company](https://pdg.neprovenance.com/endpoints#get-company-cik) — GET /company/<cik> — SEC EDGAR details. $0.005
- [SEC Financials](https://pdg.neprovenance.com/endpoints#get-company-cik-financials) — GET /company/<cik>/financials — XBRL financials. $0.008
- [Entity Search](https://pdg.neprovenance.com/endpoints#get-entity-search) — GET /entity/search?name=<name> — SEC + NPPES + 5 state SOS. $0.005

## Optional: Market, Weather, Web, Chain

- GET /price/crypto/<symbol> — Crypto price. $0.002
- GET /price/stock/<ticker> — Stock quote. $0.003
- GET /weather/<lat,lon> — Weather + forecast. $0.002
- GET /news/search?q=<query> — News headlines. $0.003
- GET /web/extract?url=<url> — URL to markdown. $0.002
- GET /web/search?q=<query> — Brave Search. $0.005
- GET /chain/balance/<address> — Wallet balance. $0.002
- GET /chain/gas — Gas price. $0.001
- GET /market/search?q=<query> — Prediction markets. $0.003

## Authentication

- **Free tier**: 10 calls/day per IP across all endpoints, no auth
- **Instant trial**: POST /billing/trial/instant — 100 free credits
- **API keys**: credit packs $5/1K, $40/10K, $300/100K credits at /billing/plans ($0.005 to $0.003 a credit; most calls use 1 credit, see /endpoints)
- **x402**: USDC on Base for crypto-native agents
- **MCP**: hosted at https://pdg.neprovenance.com/mcp (streamable HTTP; send your API key as the X-API-Key header)

## Links

- [All Endpoints](https://pdg.neprovenance.com/endpoints)
- [Interactive API Docs](https://pdg.neprovenance.com/docs)
- [OpenAPI Spec](https://pdg.neprovenance.com/openapi.json)
- [Pricing](https://pdg.neprovenance.com/pricing)
- [MCP Server (PyPI)](https://pypi.org/project/pdg-mcp/)
- [GitHub](https://github.com/Lukes444/provenance-data-grid)
""".replace("{{COMPLIANCE_FROM}}", _floors()["compliance_from"]).replace("{{OTHER_FROM}}", _floors()["other_from"]))


@app.get("/.well-known/x402", include_in_schema=False)
@app.get("/.well-known/x402.json", include_in_schema=False)
async def well_known_x402():
    from core.config import get_pricing
    endpoints = [
        ("GET", "/price/crypto/{symbol}", "market_data", "crypto", "Crypto price, 24h change, volume, market cap"),
        ("GET", "/price/stock/{ticker}", "market_data", "stock", "Stock quote, day range, volume"),
        ("GET", "/price/verified/crypto/{symbol}", "market_data", "verified_crypto", "3-source verified crypto price with attestation"),
        ("GET", "/price/crypto", "market_data", "crypto", "Top cryptocurrencies by market cap"),
        ("GET", "/weather/{coordinates}", "market_data", "weather", "Weather conditions + 48h forecast"),
        ("GET", "/weather-us/{coordinates}", "market_data", "weather", "US weather from Weather.gov"),
        ("GET", "/news/search", "market_data", "news", "News headlines by keyword"),
        ("GET", "/news/headlines", "market_data", "news", "Top headlines by topic"),
        ("GET", "/web/extract", "web_extract", "extract", "URL to clean markdown"),
        ("POST", "/web/extract-batch", "web_extract", "extract_batch", "Batch URL extraction (up to 5)"),
        ("GET", "/web/search", "web_extract", "search", "Web search via Brave Search"),
        ("GET", "/entity/search", "entity_verify", "search", "Business entity search across multiple sources"),
        ("GET", "/sanctions/screen", "entity_verify", "sanctions", "OFAC SDN sanctions screening"),
        ("GET", "/compliance/screen", "entity_verify", "compliance", "Compound compliance: OFAC + LEIE exclusions"),
        ("GET", "/recall/search", "entity_verify", "recall", "FDA drug and device recall search"),
        ("GET", "/provider/search", "entity_verify", "provider", "Healthcare provider search (9.89M records)"),
        ("GET", "/provider/at-address", "entity_verify", "provider", "Providers at a specific address"),
        ("GET", "/company/{cik}", "entity_verify", "search", "SEC company details by CIK"),
        ("GET", "/company/{cik}/financials", "entity_verify", "officers", "SEC company financials from XBRL"),
        ("GET", "/intelligence/entity", "entity_verify", "intelligence", "Cross-source entity intelligence with attestation"),
        ("GET", "/address/enrich", "entity_verify", "address_enrich", "Multi-source address enrichment"),
        ("GET", "/chain/balance/{address}", "chain_reads", "balance", "Wallet balance on Base/Ethereum/Arbitrum"),
        ("GET", "/chain/gas", "chain_reads", "gas", "Current gas price"),
        ("GET", "/chain/tx/{tx_hash}", "chain_reads", "tx", "Transaction details by hash"),
        ("GET", "/market/search", "prediction_markets", "search", "Prediction market search"),
        ("GET", "/market/quote/{market_id}", "prediction_markets", "quote", "Prediction market quote"),
        ("GET", "/workflow/vendor-check", "entity_verify", "vendor_check", "Vendor check in one call: OFAC + OIG LEIE + state business registry, with a risk tier"),
        ("GET", "/workflow/provider-verify", "entity_verify", "provider_verify", "Provider verification in one call: NPI record + OIG LEIE exclusion check"),
    ]
    resources = []
    for method, path, service, endpoint, description in endpoints:
        price = get_pricing(service, endpoint)
        resources.append({
            "method": method,
            "resource": f"https://pdg.neprovenance.com{path}",
            "description": description,
            "accepts": [{
                "scheme": "exact",
                "network": "eip155:8453",
                "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                "amount": str(round(price * 1_000_000)),
                "payTo": settings.settlement_wallet,
                "maxTimeoutSeconds": 300,
            }],
        })
    return {
        "x402Version": 2,
        "name": "Provenance Data Grid",
        "description": "Verified data endpoints for AI agents. Entity intelligence, sanctions screening, healthcare providers, SEC filings, market data.",
        "contact": "support@neprovenance.com",
        "resources": resources,
    }


# --- Health and metrics ---

@app.get("/signing/public-key", tags=["system"], openapi_extra={"security": []})
async def signing_public_key():
    """Public key for verifying Fleet response signatures.

    Use this to verify any response with an 'attestation' field.
    Algorithm: Ed25519. Signature covers SHA-256 of canonical JSON payload.
    """
    from core.signing import get_public_key_hex
    return {
        "public_key": get_public_key_hex(),
        "algorithm": "Ed25519",
        "usage": "Verify the 'attestation.signature' field in signed responses. "
                 "The signature covers SHA-256(canonical_json(data + attestation_type + timestamp)).",
    }


@app.get("/health", tags=["system"], openapi_extra={"security": []})
async def health():
    """Service health with upstream source status. Returns 'ok' or 'degraded' with details on which sources are down."""
    from core.fallback import get_upstream_health

    services = {}
    for svc in ["chain_reads", "web_extract", "entity_verify", "market_data", "prediction_markets"]:
        services[svc] = "enabled" if is_service_enabled(svc) else "disabled"

    upstream = get_upstream_health()
    degraded = [k for k, v in upstream.items() if v.get("status") == "degraded"]

    return {
        "status": "degraded" if degraded else "ok",
        "services": services,
        "upstream": upstream,
        "degraded_sources": degraded,
    }


@app.get("/metrics", tags=["system"], openapi_extra={"security": []})
async def get_metrics():
    """Call counts, response times, revenue, cache stats, and unique payers per endpoint."""
    return {
        **metrics.get_metrics(),
        "cache": cache_stats(),
    }


@app.get("/dashboard", include_in_schema=False, response_class=HTMLResponse)
async def dashboard(request: Request, key: str = ""):
    """Owner dashboard — auth required via DASHBOARD_KEY."""
    from fastapi.responses import Response

    # Auth check
    if settings.dashboard_key:
        cookie_key = request.cookies.get("pdg_dash", "")
        if key != settings.dashboard_key and cookie_key != settings.dashboard_key:
            return HTMLResponse(
                content='<html><body style="background:#0f1117;color:#e0e0e0;font-family:system-ui;display:flex;justify-content:center;align-items:center;height:100vh;margin:0">'
                '<form method="get" style="text-align:center"><h2 style="color:#fff;margin-bottom:16px">Dashboard</h2>'
                '<input name="key" type="password" placeholder="Dashboard key" style="padding:10px 14px;border-radius:8px;border:1px solid #333;background:#1a1d27;color:#fff;font-size:14px;width:240px">'
                '<br><button style="margin-top:12px;padding:10px 24px;border-radius:8px;border:none;background:#9b3024;color:#fff;font-weight:700;cursor:pointer">Enter</button></form></body></html>',
                status_code=200)

    import psycopg2
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    uptime_all = uptime_24h = "N/A"
    total_checks = 0
    failed_checks = 0
    monitoring_since = "N/A"
    sam_count = 0
    api_keys_issued = 0
    api_keys_total_credits = 0
    api_keys_credits_used = 0

    try:
        db_kwargs = {
            "host": settings.fleet_db_host,
            "dbname": settings.fleet_db_name,
            "user": settings.fleet_db_user,
        }
        if hasattr(settings, "fleet_db_password") and settings.fleet_db_password:
            db_kwargs["password"] = settings.fleet_db_password
        conn = psycopg2.connect(**db_kwargs)
        cur = conn.cursor()

        cur.execute("""
            SELECT count(*), count(*) FILTER (WHERE passed), min(checked_at)
            FROM fleet.uptime_log
        """)
        row = cur.fetchone()
        if row and row[0] > 0:
            total_checks = row[0]
            failed_checks = row[0] - row[1]
            uptime_all = f"{100.0 * row[1] / row[0]:.2f}%"
            if row[2]:
                monitoring_since = row[2].strftime("%Y-%m-%d %H:%M UTC")

        cur.execute("""
            SELECT count(*), count(*) FILTER (WHERE passed)
            FROM fleet.uptime_log WHERE checked_at > now() - interval '24 hours'
        """)
        row = cur.fetchone()
        if row and row[0] > 0:
            uptime_24h = f"{100.0 * row[1] / row[0]:.2f}%"

        try:
            cur.execute("SELECT count(*) FROM fleet.sam_entities")
            sam_count = cur.fetchone()[0]
        except Exception:
            conn.rollback()

        try:
            cur.execute("""
                SELECT count(*),
                       coalesce(sum(total_credits_purchased), 0),
                       coalesce(sum(total_credits_purchased - credits_remaining), 0)
                FROM fleet.api_keys
            """)
            row = cur.fetchone()
            if row:
                api_keys_issued = row[0]
                api_keys_total_credits = row[1]
                api_keys_credits_used = row[2]
        except Exception:
            conn.rollback()

        cur.close()
        conn.close()
    except Exception:
        pass

    m = metrics.get_metrics()
    uptime_secs = m.get("uptime_seconds", 0)
    totals = m.get("totals", {})
    total_calls = totals.get("calls", 0)
    free_calls = totals.get("free_tier", 0)
    api_calls = totals.get("api_key", 0)
    x402_calls = totals.get("x402_paid", 0)
    calls_402 = totals.get("payment_required_402", 0)
    unique_ips = m.get("unique_ips", 0)
    status_codes = m.get("status_codes", {})
    hours = uptime_secs / 3600 if uptime_secs else 0

    # Conversion rate: free tier users who also made paid calls
    paid_calls = api_calls + x402_calls
    data_served = free_calls + paid_calls

    # Stripe revenue estimate from credits purchased
    stripe_revenue = 0
    if api_keys_total_credits >= 100_000:
        stripe_revenue = api_keys_total_credits * 0.003
    elif api_keys_total_credits >= 10_000:
        stripe_revenue = api_keys_total_credits * 0.004
    elif api_keys_total_credits > 0:
        stripe_revenue = api_keys_total_credits * 0.005

    # Status code summary
    status_rows = ""
    for code in sorted(status_codes.keys()):
        count = status_codes[code]
        label = {200: "OK", 402: "Payment Required", 404: "Not Found", 422: "Validation Error", 400: "Bad Request", 429: "Rate Limited", 500: "Server Error", 503: "Unavailable"}.get(code, "")
        color = "#22c55e" if code == 200 else "#f59e0b" if code == 402 else "#ef4444" if code >= 500 else "#e0e0e0"
        status_rows += f'<tr><td style="color:{color}"><strong>{code}</strong> {label}</td><td>{count:,}</td></tr>\n'

    # Endpoint table with payment breakdown
    endpoint_rows = ""
    eps = m.get("endpoints", {})
    sorted_eps = sorted(eps.items(), key=lambda x: x[1].get("calls", 0), reverse=True)
    for ep, data in sorted_eps:
        if ep in ("/dashboard", "/favicon.ico", "/"):
            continue
        calls = data.get("calls", 0)
        avg_ms = data.get("avg_response_ms", 0)
        ft = data.get("free_tier", 0)
        ak = data.get("api_key", 0)
        pr = data.get("payment_required", 0)
        x4 = data.get("x402_paid", 0)
        errors = data.get("errors", 0)
        err_class = ' class="err"' if errors > 0 else ""
        # Color the payment breakdown
        breakdown = []
        if ft: breakdown.append(f'<span style="color:#22c55e">{ft} free</span>')
        if ak: breakdown.append(f'<span style="color:#3b82f6">{ak} key</span>')
        if x4: breakdown.append(f'<span style="color:#a855f7">{x4} x402</span>')
        if pr: breakdown.append(f'<span style="color:#f59e0b">{pr} 402</span>')
        breakdown_str = " / ".join(breakdown) if breakdown else "-"
        endpoint_rows += f"<tr><td><code>{ep}</code></td><td>{calls:,}</td><td>{breakdown_str}</td><td>{avg_ms:.0f}ms</td><td{err_class}>{errors}</td></tr>\n"

    html = f"""\
<!DOCTYPE html>
<html><head>
<title>PDG Dashboard</title>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 1000px; margin: 40px auto; padding: 0 20px; background: #0f1117; color: #e0e0e0; }}
  h1 {{ color: #fff; margin-bottom: 4px; }}
  h2 {{ color: #fff; font-size: 16px; margin: 30px 0 12px; }}
  .sub {{ color: #888; margin-bottom: 30px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-bottom: 12px; }}
  .card {{ background: #1a1d27; border-radius: 10px; padding: 16px; }}
  .card .label {{ color: #888; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; }}
  .card .value {{ font-size: 24px; font-weight: 700; color: #fff; margin-top: 4px; }}
  .card .value.green {{ color: #22c55e; }}
  .card .value.blue {{ color: #3b82f6; }}
  .card .value.purple {{ color: #a855f7; }}
  .card .value.amber {{ color: #f59e0b; }}
  .card .detail {{ font-size: 11px; color: #666; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; background: #1a1d27; border-radius: 10px; overflow: hidden; }}
  th {{ text-align: left; padding: 10px 14px; background: #22252f; color: #888; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; }}
  td {{ padding: 8px 14px; border-top: 1px solid #22252f; font-size: 13px; }}
  code {{ color: #60a5fa; font-size: 12px; }}
  .err {{ color: #ef4444; }}
  .foot {{ color: #555; font-size: 12px; margin-top: 20px; text-align: center; }}
  .section-label {{ color: #888; font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 8px; }}
</style>
</head><body>
<h1>Provenance Data Grid</h1>
<p class="sub">Owner Dashboard &mdash; {now.strftime("%Y-%m-%d %H:%M UTC")}</p>

<div class="section-label">Infrastructure</div>
<div class="cards">
  <div class="card"><div class="label">Uptime (all)</div><div class="value green">{uptime_all}</div><div class="detail">Since {monitoring_since}</div></div>
  <div class="card"><div class="label">Uptime (24h)</div><div class="value green">{uptime_24h}</div><div class="detail">{total_checks:,} checks, {failed_checks} failed</div></div>
  <div class="card"><div class="label">Process Uptime</div><div class="value">{hours:.1f}h</div></div>
  <div class="card"><div class="label">SAM.gov Entities</div><div class="value">{sam_count:,}</div></div>
</div>

<div class="section-label">Traffic (since restart)</div>
<div class="cards">
  <div class="card"><div class="label">Total Requests</div><div class="value">{total_calls:,}</div></div>
  <div class="card"><div class="label">Unique IPs</div><div class="value">{unique_ips:,}</div><div class="detail">Via CF-Connecting-IP</div></div>
  <div class="card"><div class="label">Data Served</div><div class="value green">{data_served:,}</div><div class="detail">Free + paid 200s</div></div>
  <div class="card"><div class="label">402 Paywalls</div><div class="value amber">{calls_402:,}</div><div class="detail">Hit paywall after free tier</div></div>
</div>

<div class="section-label">Payment Methods (since restart)</div>
<div class="cards">
  <div class="card"><div class="label">Free Tier</div><div class="value green">{free_calls:,}</div><div class="detail">10/day per IP, all endpoints</div></div>
  <div class="card"><div class="label">API Key</div><div class="value blue">{api_calls:,}</div><div class="detail">{api_keys_issued} keys issued</div></div>
  <div class="card"><div class="label">x402 On-Chain</div><div class="value purple">{x402_calls:,}</div></div>
  <div class="card"><div class="label">Total Paid</div><div class="value">{paid_calls:,}</div></div>
</div>

<div class="section-label">Revenue</div>
<div class="cards">
  <div class="card"><div class="label">API Key Credits Sold</div><div class="value">{api_keys_total_credits:,}</div><div class="detail">{api_keys_credits_used:,} used</div></div>
  <div class="card"><div class="label">Stripe Revenue (est)</div><div class="value green">${stripe_revenue:,.2f}</div></div>
  <div class="card"><div class="label">x402 Settlements</div><div class="value purple">{x402_calls}</div><div class="detail">This session (on-chain USDC)</div></div>
</div>

<h2>Status Codes</h2>
<table>
<tr><th>Status</th><th>Count</th></tr>
{status_rows}
</table>

<h2>Endpoint Traffic</h2>
<table>
<tr><th>Endpoint</th><th>Calls</th><th>Breakdown</th><th>Avg</th><th>Errors</th></tr>
{endpoint_rows}
</table>

<p class="foot">Traffic counters reset on service restart. Uptime and API keys persist in database.<br>
<span style="color:#22c55e">green</span> = free &nbsp; <span style="color:#3b82f6">blue</span> = API key &nbsp; <span style="color:#a855f7">purple</span> = x402 &nbsp; <span style="color:#f59e0b">amber</span> = 402 paywall</p>
</body></html>"""

    response = HTMLResponse(content=html)
    # Set auth cookie so they don't need the key param every time
    if key == settings.dashboard_key:
        response.set_cookie("pdg_dash", key, httponly=True, secure=True, max_age=86400 * 30, samesite="strict")
    return response


@app.middleware("http")
async def guard_template_placeholders(request: Request, call_next):
    """Catch template placeholder URLs from MCP crawlers and return helpful 400s.
    Crawlers send :symbol, {cik}, %3Avar1 as literal path params."""
    path = request.url.path

    if _PLACEHOLDER_RE.search(path) or _BRACES_RE.search(path):
        example = _find_route_example(path)
        content = {
            "error": "invalid_parameter",
            "message": (
                f"The URL contains a template placeholder instead of a real value. "
                f"Replace the placeholder with an actual parameter."
            ),
            "requested_path": path,
        }
        if example:
            content["correct_usage"] = {
                "example_url": f"https://pdg.neprovenance.com{example['path']}",
                "description": example["description"],
            }
            if "params" in example:
                content["correct_usage"]["expected_parameter"] = example["params"]
            if "note" in example:
                content["correct_usage"]["note"] = example["note"]
        content["quick_start"] = {
            "message": "Get instant API access: POST /billing/trial/instant (no body needed) → returns api_key → use as X-API-Key header",
            "docs": "https://pdg.neprovenance.com/docs",
            "all_endpoints": "https://pdg.neprovenance.com/openapi.json",
        }
        return ORJSONResponse(status_code=400, content=content)

    # Let the request through; intercept 404s to add helpful suggestions
    response = await call_next(request)

    if response.status_code == 404 and path not in ("/favicon.ico",):
        example = _find_route_example(path)
        if example:
            content = {
                "error": "not_found",
                "message": f"No endpoint at {path}.",
                "did_you_mean": {
                    "url": f"https://pdg.neprovenance.com{example['path']}",
                    "description": example["description"],
                },
            }
            if "note" in example:
                content["did_you_mean"]["note"] = example["note"]
            content["quick_start"] = "POST https://pdg.neprovenance.com/billing/trial/instant (no body) → get api_key → use as X-API-Key header"
            content["docs"] = "https://pdg.neprovenance.com/docs"
            return ORJSONResponse(status_code=404, content=content)

    return response


@app.middleware("http")
async def handle_head_requests(request: Request, call_next):
    """Convert HEAD requests to GET, return response without body.
    Probers and trust scorers use HEAD to check if endpoints are alive."""
    if request.method == "HEAD":
        request._method = "GET"
        request.scope["method"] = "GET"
        response = await call_next(request)
        from starlette.responses import Response
        return Response(
            content=b"",
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )
    return await call_next(request)


@app.middleware("http")
async def track_and_limit(request: Request, call_next):
    path = request.url.path

    # Rate limit (skip free paths)
    if path not in ("/health", "/metrics", "/docs", "/openapi.json", "/docs/oauth2-redirect", "/redoc"):
        from core.x402_middleware import _get_client_ip
        client_ip = _get_client_ip(request)  # real client, not the Cloudflare edge IP
        key = get_rate_limit_key(client_ip, path.split("/")[1] if "/" in path else path)
        allowed, remaining = check_rate_limit(key, per_minute=60)
        if not allowed:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded. Max 60 requests per minute per endpoint."},
                headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )

    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    # Our own health monitor (scripts/health_monitor.py, fleet-monitor.timer on OVH)
    # calls 127.0.0.1 directly with this User-Agent. It is not a customer: keep it
    # out of the public "calls served" count, and mark it in the call log.
    internal = (
        (request.headers.get("user-agent") or "").startswith(MONITOR_UA)
        and not request.headers.get("cf-connecting-ip")
        and (request.client.host if request.client else "") in ("127.0.0.1", "::1")
    )

    # Don't track health/metrics/static endpoints
    if not internal and path not in ("/health", "/metrics", "/docs", "/openapi.json", "/favicon.ico"):
        client_ip = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
        payment_method = response.headers.get("X-Payment-Method", "")
        metrics.record_call(
            endpoint=path,
            response_ms=elapsed_ms,
            price_usd=0,
            cached=response.headers.get("X-Fleet-Cached") == "true",
            error=response.status_code >= 500,
            payment_method=payment_method,
            status_code=response.status_code,
            client_ip=client_ip,
        )

    if path not in ("/health", "/metrics"):
        try:
            from core.call_log import record, ip_hash
            from core.x402_middleware import _get_client_ip
            # Person screening: which customer (a hash of the key, never the key), for misuse monitoring.
            key_id = ""
            if request.headers.get("x-api-key") and "person" in (request.query_params.get("subject"),
                                                                 response.headers.get("X-Screen-Subject")):
                from core.api_keys import key_hash
                key_id = key_hash(request.headers["x-api-key"])[:12]
            record(
                m=request.method,
                path=path[:200],
                status=response.status_code,
                ms=round(elapsed_ms, 1),
                pay=response.headers.get("X-Payment-Method", ""),
                key=bool(request.headers.get("x-api-key")),
                x402=bool(request.headers.get("payment-signature") or request.headers.get("x-payment")),
                trial_issued=bool(response.headers.get("X-Trial-Credits")),
                ip=ip_hash(_get_client_ip(request)),
                ua=(request.headers.get("user-agent") or "")[:200],
                ref=(request.headers.get("referer") or "")[:200],
                internal=internal,
                subject=(request.query_params.get("subject") or response.headers.get("X-Screen-Subject") or "")[:20],
                purpose=(request.query_params.get("purpose") or response.headers.get("X-Screen-Purpose") or "")[:40],
                key_id=key_id,
            )
        except Exception:
            pass

    response.headers["X-Fleet-Response-Ms"] = f"{elapsed_ms:.1f}"
    return response


@app.middleware("http")
async def add_discovery_headers(request: Request, call_next):
    """Add agent discovery Link headers to all responses."""
    response = await call_next(request)
    response.headers["Link"] = (
        '</.well-known/ard.json>; rel="ai-catalog", '
        '</.well-known/mcp.json>; rel="mcp-server-card", '
        '</llms.txt>; rel="llms-txt"'
    )
    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )
