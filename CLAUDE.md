# Fleet — Agent Payment Infrastructure

## What This Is
A suite of x402-paywalled data services and builder code integrations that earn revenue from the agentic economy. Built by Mike Luekens (solo founder, also runs NE Provenance — a property intelligence platform for New England).

## Session Startup
1. Read `docs/STATE.md` for current project status
2. Read `docs/BUILD_PLAN.md` sections 1-4 for context and architecture
3. Check if services are running: `ps aux | grep uvicorn`
4. Check uptime monitor status if deployed
5. State what you understand and confirm today's task

## Critical Rules
1. **Never create accounts, accept terms, or register for anything.** Mike does all registrations. See `docs/OWNER_SETUP_GUIDE.md`.
2. **Never commit secrets.** API keys, builder codes, and wallet addresses go in `.env` files outside the repo. Config templates use `.example` suffix.
3. **Never send real money.** All blockchain interactions use testnets until Mike explicitly approves mainnet.
4. **Never write to NE Provenance tables.** The property data adapter is read-only. Use `scripts/foundation/db_config.py` from `/main/nep-data/` for connection.
5. **Uptime is the moat.** 79% of x402 endpoints fail probes. Every service must have health checks, retry logic, and graceful degradation. If an upstream source is down, return a cached response or a clear error — never hang.
6. **Price at $0.002-$0.008 for simple reads, $0.005-$0.01 for enriched data.** The market anchor is $0.02 but highest-adoption services undercut it.
7. **Every transaction carries builder codes.** The ERC-8021 suffix must be appended to all Base transactions via `tollkit`. Kalshi/Polymarket/Hyperliquid builder codes must be attached to all relevant orders.
8. **Free data sources only unless Mike approves paid sources.** The business model is aggregation and reliability, not reselling licensed data.
9. **Ask, don't guess** on anything in `docs/BUILD_PLAN.md` section 8 (open questions).

## Environment

### Paths
| What | Path |
|------|------|
| Fleet root | `/main/Non-NEP-projects/fleet` |
| NE Provenance data | `/main/nep-data` |
| NE Provenance DB config | `/main/nep-data/scripts/foundation/db_config.py` |
| Config templates | `config/` |
| Active config | `.env` (not in repo) |

### Stack
- **Language:** Python 3.12 (FastAPI + uvicorn)
- **Database:** PostgreSQL 17 (shared with NE Provenance, separate schema `fleet`)
- **Settlement chain:** Base (eip155:8453) via Coinbase CDP
- **x402 facilitator:** Coinbase CDP facilitator
- **USDC contract (Base):** `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`
- **Deployment:** Linux workstation (lukes-t7920), Cloudflare tunnel for public access

### Key Dependencies
- `fastapi`, `uvicorn` — API server
- `httpx` — async HTTP client for upstream APIs
- `web3` — blockchain RPC interactions
- `ox` — ERC-8021 suffix generation
- `readability-lxml`, `markdownify` — HTML to clean markdown
- `psycopg2`, `sqlalchemy` — PostgreSQL (NE Provenance read-only)
- `cachetools` — in-memory response caching

## Architecture
See `docs/BUILD_PLAN.md` section 4 for full architecture. Summary:

```
Request → x402 Middleware (HTTP 402 / payment verification)
       → Service Router (chain_reads | web_extract | entity_verify | market_data | prediction_markets)
       → Upstream Data Source (free APIs, NE Provenance DB, RPC nodes)
       → Response + Builder Code Attribution
```

Every service is a FastAPI router mounted on the main app. The x402 middleware handles payment verification for all routes. The tollkit library appends builder codes to all settlement transactions.

## Code Standards
- Each service is self-contained in its own directory with `router.py`, `upstream.py` (data source clients), and `cache.py`
- All upstream calls use `httpx.AsyncClient` with timeouts (5s default, 10s max)
- All responses follow a standard envelope: `{"data": {...}, "source": "...", "cached": bool, "timestamp": "..."}`
- Health check at `/health` returns status of all upstream sources
- Metrics at `/metrics` returns call counts, revenue, error rates per endpoint
