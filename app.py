"""Fleet — Agent Payment Infrastructure. Main FastAPI application."""

import time
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.config import settings, is_service_enabled
from core.metrics import metrics
from core.cache import cache_stats
from core.http_client import close_client
from core.x402_middleware import create_x402_middleware
from core.rate_limit import check_rate_limit, get_rate_limit_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print(f"Fleet starting on {settings.host}:{settings.port}")
    yield
    # Shutdown
    await close_client()
    print("Fleet shut down")


app = FastAPI(
    title="Provenance Data Grid",
    description=(
        "Compliance screening and entity intelligence API for AI agents and developers. "
        "OFAC sanctions, OIG LEIE exclusions, FINRA BrokerCheck, FDA recalls, 9.89M healthcare "
        "providers, SEC filings, business entity search. Six compliance databases in one API. "
        "100 free calls/day, then $0.005/call. MCP server: pip install pdg-mcp"
    ),
    version="0.1.0",
    contact={"name": "New England Provenance LLC", "email": "support@neprovenance.com", "url": "https://pdg.neprovenance.com"},
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    docs_url="/docs",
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



# --- Trust page + static assets ---

STATIC_DIR = Path(__file__).parent / "static"

# Serve static assets (favicon, og-image, apple-touch-icon)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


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

Sitemap: https://pdg.neprovenance.com/openapi.json
""")


@app.get("/.well-known/agent-card.json", include_in_schema=False)
async def agent_card():
    return {
        "name": "Provenance Data Grid",
        "description": "Compliance and entity intelligence for AI agents. OFAC sanctions screening, 9.89M healthcare providers, SEC filings, business entity search. Plus market data, weather, and web extraction. 28 endpoints with free tier, API key, or x402 payment on Base.",
        "url": "https://pdg.neprovenance.com",
        "provider": {
            "organization": "New England Provenance LLC",
            "url": "https://neprovenance.com",
        },
        "version": "0.1.0",
        "capabilities": {
            "free_tier": {
                "calls_per_day": 100,
                "note": "100 free calls per endpoint group per IP per day, no auth required",
            },
            "api_key": {
                "header": "X-API-Key",
                "purchase": "https://pdg.neprovenance.com/billing/plans",
                "plans": {"starter": "1000 calls/$5", "growth": "10000 calls/$40", "scale": "100000 calls/$300"},
            },
            "x402": {
                "network": "eip155:8453",
                "asset": "USDC",
                "facilitator": "https://api.cdp.coinbase.com/platform/v2/x402",
                "priceRange": "$0.001-$0.025",
            },
        },
        "documentationUrl": "https://pdg.neprovenance.com/docs",
        "openApiUrl": "https://pdg.neprovenance.com/openapi.json",
        "llmsTxtUrl": "https://pdg.neprovenance.com/llms.txt",
        "x402DiscoveryUrl": "https://pdg.neprovenance.com/.well-known/x402",
        "contactEmail": "support@neprovenance.com",
    }


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def trust_page():
    index = STATIC_DIR / "index.html"
    if index.exists():
        return HTMLResponse(content=index.read_text())
    return HTMLResponse(content="<h1>Fleet Data Services</h1><p><a href='/docs'>API Docs</a></p>")


# --- Discovery files ---

@app.get("/llms.txt", include_in_schema=False)
async def llms_txt():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(content="""\
# Provenance Data Grid

> Compliance screening API for AI agents and developers. Screen names against OFAC sanctions (19,596), OIG LEIE exclusions (84,224), and SAM.gov debarment in one call. Search 9.89M healthcare providers, 275K+ FINRA brokers, 78K+ FDA recalls, SEC filings, and business entities across 5 states. Six compliance databases that normally require manual searches on separate government sites — bundled into one API. 100 free calls/day, then $0.005/call. MCP server: pip install pdg-mcp.

No sales call, no contract, no minimum. Enterprise compliance tools cost $10K-$100K/year. Government sites have no API. We give developers and AI agents instant programmatic access to all of it.

## Compliance & Entity Endpoints

- [OFAC Sanctions Screen](https://pdg.neprovenance.com/sanctions/screen?name=test): Fuzzy match against 19,596 SDN entries. $0.005/call.
- [Healthcare Provider Search](https://pdg.neprovenance.com/provider/search?name=smith): 9.89M US providers by name/NPI/specialty. $0.005/call.
- [SEC Company](https://pdg.neprovenance.com/company/320193): Company details + filings by CIK. $0.005/call.
- [SEC Financials](https://pdg.neprovenance.com/company/320193/financials): Revenue, net income, assets from XBRL. $0.008/call.
- [Entity Search](https://pdg.neprovenance.com/entity/search?name=Acme): Business lookup across SEC, NPPES, 5 state SOS databases. $0.005/call.
- [Federal Entity](https://pdg.neprovenance.com/entity/federal?name=Acme): SAM.gov contractor lookup with certifications. $0.008/call.
- [Compound Compliance Screen](https://pdg.neprovenance.com/compliance/screen?name=test): OFAC + LEIE + SAM.gov debarment in one call. $0.015/call.
- [FINRA BrokerCheck](https://pdg.neprovenance.com/broker/search?name=smith): 275K+ brokers, 32K+ firms, disciplinary history. $0.005/call.
- [FDA Drug Recalls](https://pdg.neprovenance.com/recall/search?query=pfizer): 18K+ drug enforcement actions with severity. $0.005/call.
- [FDA Device Recalls](https://pdg.neprovenance.com/recall/search?query=medtronic&type=device): 60K+ device recall records. $0.005/call.
- [Entity Intelligence](https://pdg.neprovenance.com/intelligence/entity?name=Acme): Cross-source report with confidence score + attestation. $0.025/call.
- [Address Enrichment](https://pdg.neprovenance.com/address/enrich?address=123+Main&state=MA): Property + providers + entities at address. $0.008/call.

## Market Data, Weather & Web Endpoints

- [Crypto Price](https://pdg.neprovenance.com/price/crypto/btc): Current price, 24h change, volume, market cap. $0.002/call.
- [Stock Quote](https://pdg.neprovenance.com/price/stock/AAPL): US stock price, day range, volume. $0.003/call.
- [Verified Crypto Price](https://pdg.neprovenance.com/price/verified/crypto/btc): 3-source consensus with Ed25519 signature. $0.01/call.
- [Weather](https://pdg.neprovenance.com/weather/42.36,-71.06): Current conditions + 48h forecast worldwide. $0.002/call.
- [US Weather (NWS)](https://pdg.neprovenance.com/weather-us/42.36,-71.06): Weather.gov data + alerts for US locations. $0.002/call.
- [News Search](https://pdg.neprovenance.com/news/search?q=bitcoin): Headlines by keyword. $0.003/call.
- [Web Extract](https://pdg.neprovenance.com/web/extract?url=https://example.com): URL to clean markdown. $0.002/call.
- [Web Search](https://pdg.neprovenance.com/web/search?q=test): Brave Search structured results. $0.005/call.
- [Chain Balance](https://pdg.neprovenance.com/chain/balance/0x0): Wallet balance on Base/Ethereum/Arbitrum. $0.002/call.
- [Gas Price](https://pdg.neprovenance.com/chain/gas): Current gas on Base/Ethereum/Arbitrum. $0.001/call.
- [Prediction Market Search](https://pdg.neprovenance.com/market/search?q=election): Polymarket + Kalshi markets. $0.003/call.

## Technical

- [OpenAPI Spec](https://pdg.neprovenance.com/openapi.json): Full API specification.
- [API Docs](https://pdg.neprovenance.com/docs): Interactive documentation.
- [Health](https://pdg.neprovenance.com/health): Service status and upstream health.
- [Signing Key](https://pdg.neprovenance.com/signing/public-key): Ed25519 public key for verifying attestations.

## Payment

Four options:

1. **Free tier**: 100 calls/day per endpoint group per IP. No signup.
2. **Free trial key**: 100 free API calls. `POST https://pdg.neprovenance.com/billing/trial` with `{"email": "you@example.com"}`. Returns an API key instantly. One per email.
3. **API key**: Buy credit packs ($5 for 1K calls, $40 for 10K, $300 for 100K) at https://pdg.neprovenance.com/billing/plans. Include `X-API-Key: pdg_...` header.
4. **x402 protocol**: Pay per call in USDC on Base. Send request → receive 402 with payment requirements → sign USDC transfer → resend with payment header.
""")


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
        ("GET", "/entity/federal", "entity_verify", "federal", "SAM.gov federal entity lookup"),
        ("GET", "/sanctions/screen", "entity_verify", "sanctions", "OFAC SDN sanctions screening"),
        ("GET", "/compliance/screen", "entity_verify", "compliance", "Compound compliance: OFAC + LEIE + SAM debarment"),
        ("GET", "/broker/search", "entity_verify", "broker", "FINRA BrokerCheck broker/firm search"),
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
                "amount": str(int(price * 1_000_000)),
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
  <div class="card"><div class="label">Free Tier</div><div class="value green">{free_calls:,}</div><div class="detail">100/day per IP per endpoint</div></div>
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
        client_ip = request.client.host if request.client else "unknown"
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

    # Don't track health/metrics/static endpoints
    if path not in ("/health", "/metrics", "/docs", "/openapi.json", "/favicon.ico"):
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

    response.headers["X-Fleet-Response-Ms"] = f"{elapsed_ms:.1f}"
    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )
