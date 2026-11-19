# Fleet — Current State

**Last updated:** 2026-11-19 (end of initial build session)
**Phase:** Build complete. Awaiting CDP API key + wallet address to go live.

---

## Quick Summary for New Agents

Fleet is a suite of 27 x402-paywalled API endpoints that sell data to AI agents for fractions of a cent per call. It aggregates free public data sources into reliable, fast, normalized endpoints. 22 of 27 endpoints work right now without any API keys. The remaining 5 need keys that Mike is currently obtaining (see OWNER_SETUP_GUIDE.md).

**To start working on Fleet:** Read CLAUDE.md first, then this file, then BUILD_PLAN.md sections 1-4.

**Working directory:** `/main/Non-NEP-projects/fleet/`

---

## What's Built

### Code Stats
- **27 API endpoints** across 10 categories
- **~45 Python files**, ~4,500 lines of code
- **20+ MCP tools** for agent discovery
- Python 3.12 venv at `.venv/` with all deps installed
- Git repo initialized, all code committed

### Infrastructure
| Component | Status | Notes |
|---|---|---|
| FastAPI app | Done | `app.py`, port 8402 |
| x402 middleware | Done | Dry-run mode until CDP key added. Returns `X-Fleet-Price-USD` header. |
| Rate limiting | Done | 60 req/min per IP per endpoint |
| Caching (fresh) | Done | In-memory TTL per endpoint, configurable in `config/services.yaml` |
| Caching (stale fallback) | Done | Stores last good response per endpoint, serves stale data if upstream fails |
| Upstream health tracking | Done | `/health` shows status of all upstream sources |
| Metrics | Done | `/metrics` shows calls, revenue, cache stats, uptime |
| Builder code tollkit | Done | ERC-8021, Kalshi, Polymarket, Hyperliquid support |
| MCP server | Done | 20+ tools, `mcp/server.py`, JSON-RPC over stdio |
| Health monitor | Done | `scripts/health_monitor.py`, checks every 60s, logs to DB |
| OVH deploy script | Done | `scripts/deploy_ovh.sh`, rsync + systemd + data transfer |
| Start script | Done | `scripts/start.sh`, dev mode + production mode |

### Local Data
| Table | Records | Source | Loaded |
|---|---|---|---|
| `fleet.nppes_providers` | 9,891,116 | CMS NPPES Nov 2026 | Yes |
| `fleet.ofac_sdn` | 19,596 | US Treasury OFAC SDN | Yes |
| `fleet.sec_companies` | 7,993 | SEC EDGAR tickers | Yes |
| `fleet.sam_entities` | 0 | SAM.gov (needs API key) | No |
| `fleet.call_log` | 0 | Fleet operations | Ready |
| `fleet.daily_revenue` | 0 | Fleet operations | Ready |
| `fleet.uptime_log` | 0 | Health monitor | Ready |
| NE Provenance (read-only) | 4,746,447 | Public schema | Existing |

### All 27 Endpoints

**Working now (22):**
| Endpoint | Source | Price |
|---|---|---|
| `GET /price/crypto/{symbol}` | CoinGecko | $0.002 |
| `GET /price/crypto` (top list) | CoinGecko | $0.002 |
| `GET /price/stock/{ticker}` | Yahoo Finance | $0.003 |
| `GET /weather/{coords}` | Open-Meteo | $0.002 |
| `GET /weather-us/{coords}` | Weather.gov NWS | $0.002 |
| `GET /news/search?q=` | Google News RSS | $0.003 |
| `GET /news/headlines?topic=` | Google News RSS | $0.003 |
| `GET /news/trending` | GDELT | $0.003 |
| `GET /web/extract?url=` | Direct fetch + readability | $0.002 |
| `POST /web/extract-batch` | Direct fetch (parallel) | $0.008 |
| `GET /entity/search?name=` | SEC local + NPPES local + 5 state SOS | $0.005 |
| `GET /address/lookup` | NE Provenance (6 NE states) | $0.005 |
| `GET /address/enrich` | Multi-source parallel | $0.008 |
| `GET /provider/search` | Local NPPES (9.89M records) | $0.005 |
| `GET /provider/at-address` | Local NPPES | $0.005 |
| `GET /company/{cik}` | SEC EDGAR submissions API | $0.005 |
| `GET /company/{cik}/financials` | SEC EDGAR XBRL | $0.008 |
| `GET /sanctions/screen?name=` | Local OFAC SDN (19.6K entries) | $0.005 |
| `GET /market/search?q=` | Polymarket Gamma API | $0.003 |
| `GET /market/quote/{id}` | Polymarket Gamma API | $0.002 |
| `GET /health` | Internal | Free |
| `GET /metrics` | Internal | Free |

**Needs keys (5):**
| Endpoint | Needs | From |
|---|---|---|
| `GET /web/search?q=` | Brave Search API key | api.search.brave.com |
| `GET /entity/federal?name=` | SAM.gov API key | sam.gov |
| `GET /chain/balance/{addr}` | Base RPC URL | portal.cdp.coinbase.com |
| `GET /chain/gas` | Base RPC URL | portal.cdp.coinbase.com |
| `GET /chain/tx/{hash}` | Base RPC URL | portal.cdp.coinbase.com |

---

## What Mike Is Doing Now

Getting the keys and registrations listed in `docs/OWNER_SETUP_GUIDE.md`. The critical path:

1. **CDP Portal signup** at portal.cdp.coinbase.com → API key + Base RPC URL (~10 min)
2. **Settlement wallet** — his Coinbase Base deposit address (~2 min)

These two items unlock x402 payments AND Agentic.Market auto-discovery. Everything else can be added incrementally.

---

## What to Do When Keys Arrive

1. Mike creates `.env` file from `config/.env.example` with his keys
2. Test locally: `bash scripts/start.sh --dev`
3. Verify x402 middleware switches from dry-run to payment-required mode
4. Test a real x402 payment (small amount)
5. Deploy to OVH: `bash scripts/deploy_ovh.sh`
6. Set up external uptime monitor (UptimeRobot or BetterUptime)
7. Register MCP server on directories (mcpservers.org, glama.ai, smithery.ai, mcp.so)
8. Make one paid call to trigger Agentic.Market auto-indexing
9. Submit grant applications (Kalshi, Polymarket, Base)

---

## Key Files for New Agents

| File | What It Is | When to Read |
|---|---|---|
| `CLAUDE.md` | Agent instructions, critical rules, architecture | Always first |
| `docs/STATE.md` | This file — current status | After CLAUDE.md |
| `docs/BUILD_PLAN.md` | Full plan, pricing, strategy, revenue model | Before major changes |
| `docs/OWNER_SETUP_GUIDE.md` | Mike's registration checklist | When Mike has questions |
| `docs/DATA_SOURCES.md` | Research on all data sources, APIs, state SOS endpoints | Before adding data sources |
| `docs/DECISIONS.md` | Why we chose this approach | For context |
| `config/services.yaml` | Pricing, cache TTLs, feature flags | Before changing config |
| `config/.env.example` | Template for secrets | When setting up .env |
| `app.py` | Main FastAPI application | To understand routing |
| `core/` | Config, caching, metrics, rate limiting, x402 middleware, fallback layer | Infrastructure changes |
| `services/` | The 5 service modules with routers and upstream clients | Adding/fixing endpoints |
| `tollkit/` | Builder code attribution | When wiring builder codes |
| `mcp/server.py` | MCP server with 20+ tools | Agent discovery changes |
| `scripts/` | Loaders (NPPES, SEC, OFAC, SAM), deploy, health monitor, start | Operations |

---

## Architecture Diagram

```
Internet (AI agents)
  → Cloudflare Tunnel (HTTPS, DDoS protection)
    → OVH server port 8402 (systemd managed, auto-restart)
      → FastAPI app
        → Rate limiter (60/min per IP per endpoint)
        → x402 middleware (verify payment via CDP facilitator)
        → Service router
          → Fresh cache check (in-memory TTL)
          → Upstream fetch (APIs or local DB)
          → On success: store in fresh cache + stale cache, track upstream health
          → On failure: serve stale cache (up to 1hr old), mark upstream degraded
        → Response with builder code attribution headers
          → Settlement: USDC on Base to Mike's wallet
          → Attribution: ERC-8021 suffix on settlement tx
```

## Revenue Model

| Timeframe | Calls/Month | Revenue | Notes |
|---|---|---|---|
| Month 1 | 10,000 | ~$30 | Discovery indexing + seeded volume |
| Month 3 | 100,000 | ~$400 | Top 20% by uptime |
| Month 6 | 1,000,000 | ~$4,000 | Plus builder code attribution |
| Month 12 | 10,000,000 | ~$40,000 | Plus grants |

Costs: near-zero (free data sources, existing OVH server, existing Cloudflare).
