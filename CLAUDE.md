# Fleet — Agent Payment Infrastructure

## What This Is
A suite of 27 x402-paywalled API endpoints that sell commonly-needed data to AI agents for $0.002-0.008 per call. Aggregates free public data into reliable, fast, normalized endpoints. Earns via per-call USDC payments + builder code attribution fees across 4 platforms.

Built by Mike Luekens (solo founder, also runs NE Provenance — a property intelligence platform for New England at `/main/nep-data`).

**"Bottled water" model:** free public data, filtered and packaged for convenience, sold where agents are thirsty.

## Session Startup
1. Read this file (CLAUDE.md)
2. Read `docs/STATE.md` for current project status and what works
3. Check if services are running: `ps aux | grep uvicorn`
4. Check if `.env` exists (keys configured): `ls -la .env`
5. State what you understand and confirm today's task

## Critical Rules
1. **Never create accounts, accept terms, or register for anything.** Mike does all registrations. See `docs/OWNER_SETUP_GUIDE.md`.
2. **Never commit secrets.** API keys, builder codes, and wallet addresses go in `.env` (gitignored). Config templates use `.example` suffix.
3. **Never send real money.** All blockchain interactions use testnets until Mike explicitly approves mainnet.
4. **Never write to NE Provenance tables.** The property data adapter (`services/entity_verify/nep_adapter.py`) is read-only via psycopg2. It connects to the `public` schema of `neprovenance` DB. Fleet's own tables are in the `fleet` schema.
5. **Uptime is the moat.** 79% of x402 endpoints fail probes. Never return a 5xx if stale data is available. Use `core/fallback.py` to serve last-known-good responses when upstreams fail.
6. **Price at $0.002-$0.008 for simple reads, $0.005-$0.01 for enriched data.** Pricing is in `config/services.yaml`. The x402 market anchor is $0.02 — we undercut it.
7. **Every settlement transaction carries builder codes.** ERC-8021 suffix via `tollkit/builder_codes.py`.
8. **Free data sources only unless Mike approves paid sources.** The business model is aggregation and reliability, not reselling licensed data.
9. **NE Provenance condition rating is proprietary** — never expose it via Fleet. Fire protection grade is public and can be served.
10. **Ask, don't guess** on anything in `docs/BUILD_PLAN.md` section 8 (open questions).

## Environment

### Paths
| What | Path |
|------|------|
| Fleet root | `/main/Non-NEP-projects/fleet` |
| NE Provenance | `/main/nep-data` |
| Config | `config/services.yaml` (pricing, cache TTLs, feature flags) |
| Secrets | `.env` (not in repo — copy from `config/.env.example`) |
| Data files | `data/` (gitignored — NPPES zip, SEC tickers, OFAC CSV) |

### Stack
- **Language:** Python 3.12 (FastAPI + uvicorn)
- **Database:** PostgreSQL 17 — `fleet` schema in `neprovenance` DB
- **Settlement:** USDC on Base via Coinbase CDP facilitator
- **Deployment:** OVH server (same as NEP), systemd, Cloudflare Tunnel
- **Dev/test:** Local workstation (lukes-t7920)

### Key Dependencies
`fastapi`, `uvicorn`, `httpx`, `web3`, `readability-lxml`, `markdownify`, `psycopg2-binary`, `cachetools`, `pyyaml`, `python-dotenv`, `orjson`

### Database Tables (fleet schema)
- `fleet.nppes_providers` — 9.89M US healthcare providers (NPI, name, address, specialty)
- `fleet.ofac_sdn` — 19,596 OFAC sanctions entries (fuzzy-searchable)
- `fleet.sec_companies` — 7,993 SEC-listed companies (CIK, ticker, name)
- `fleet.sam_entities` — empty, ready for SAM.gov bulk load
- `fleet.call_log` — per-call metrics
- `fleet.daily_revenue` — daily rollups
- `fleet.uptime_log` — health check history

## Architecture

```
Agent Request
  → Cloudflare Tunnel (HTTPS, DDoS)
    → Rate Limiter (60/min per IP per endpoint)
      → x402 Middleware
        → No payment header? Return HTTP 402 with price
        → Valid payment? Verify via CDP facilitator, serve data
        → No CDP key? Dry-run mode (serve free, log price in header)
      → Service Router (/price, /weather, /web, /entity, /chain, /market, etc.)
        → Fresh Cache? Return immediately
        → Cache miss? Fetch from upstream
          → Success: cache fresh + stale, track upstream health, return
          → Failure: serve stale cache (up to 1hr), mark upstream degraded
      → Response envelope: {"data": ..., "meta": {"source", "cached", "stale", "timestamp"}}
```

### Fallback Strategy (core/fallback.py)
Three levels, in order:
1. **Fresh cache** — within TTL, served from memory (<1ms)
2. **Stale cache** — upstream failed, return last known good value with `"stale": true` in meta
3. **Error** — only if no stale data exists (should be rare once system has been running)

Upstream health tracked per source. `/health` endpoint reports degraded sources.

## Code Layout
```
fleet/
  app.py                          # Main FastAPI app, middleware, health, metrics
  core/
    config.py                     # .env + services.yaml loader
    cache.py                      # In-memory TTL cache
    fallback.py                   # Stale cache, upstream health, graceful degradation
    metrics.py                    # Call tracking, revenue, payer counts
    rate_limit.py                 # Per-IP per-endpoint rate limiting
    response.py                   # Standard response envelope
    http_client.py                # Shared async httpx client
    x402_middleware.py            # Payment verification (dry-run until CDP key)
  services/
    market_data/
      router.py                   # /price/*, /weather/*, /news/*
      upstream.py                 # CoinGecko, Yahoo Finance, Open-Meteo
      weather_gov.py              # Weather.gov NWS adapter
      news.py                     # Google News RSS, GDELT
    web_extract/
      router.py                   # /web/extract, /web/search
      upstream.py                 # readability + markdownify, Brave Search
    entity_verify/
      router.py                   # /entity/*, /address/*, /provider/*, /company/*, /sanctions/*
      upstream.py                 # SEC EDGAR API, NPPES API (fallback)
      nep_adapter.py              # NE Provenance read-only property lookup
      nppes_local.py              # Local NPPES DB (9.89M records)
      sec_local.py                # Local SEC company lookup
      sec_company.py              # SEC EDGAR detail + financials API
      ofac_local.py               # OFAC sanctions screening
      enrichment.py               # Cross-source address enrichment
      states/
        socrata.py                # NY, PA, CT, CO, OR SOS business entity APIs
    chain_reads/
      router.py                   # /chain/balance, /chain/gas, /chain/tx
      upstream.py                 # web3.py RPC calls
    prediction_markets/
      router.py                   # /market/search, /market/quote
      upstream.py                 # Polymarket Gamma API, Kalshi API
  tollkit/
    builder_codes.py              # ERC-8021, Kalshi, Polymarket, Hyperliquid
  mcp/
    server.py                     # MCP server (20+ tools, JSON-RPC over stdio)
  scripts/
    start.sh                      # Start server (dev or production mode)
    deploy_ovh.sh                 # Deploy to OVH production
    health_monitor.py             # Uptime checker (60s interval)
    load_nppes.py                 # Load 9.89M NPPES records
    load_sec_tickers.py           # Load SEC company tickers
    load_ofac.py                  # Load OFAC sanctions list
    load_sam.py                   # Load SAM.gov entities (needs API key)
  config/
    services.yaml                 # Pricing, cache TTLs, rate limits
    .env.example                  # Template for secrets
  docs/
    BUILD_PLAN.md                 # Comprehensive plan (11 sections)
    OWNER_SETUP_GUIDE.md          # Mike's registration checklist
    STATE.md                      # Current status (keep updated)
    DATA_SOURCES.md               # Data source research
    DECISIONS.md                  # Decision log
```

## Common Operations

### Start dev server
```bash
cd /main/Non-NEP-projects/fleet
source .venv/bin/activate
bash scripts/start.sh --dev
```

### Test an endpoint
```bash
curl -s http://127.0.0.1:8402/price/crypto/btc | python3 -m json.tool
```

### Deploy to OVH
```bash
bash scripts/deploy_ovh.sh
```

### Load/refresh data
```bash
python scripts/load_nppes.py          # 9.89M records, ~30 min
python scripts/load_sec_tickers.py    # 10K records, instant
python scripts/load_ofac.py           # 19.6K records, instant
python scripts/load_sam.py --state MA # Needs SAM_GOV_API_KEY in .env
```

### Run health monitor
```bash
python scripts/health_monitor.py              # Continuous (every 60s)
python scripts/health_monitor.py --once       # Single check
```
