# Provenance Data Grid — Current State

**Last updated:** 2026-11-29
**Phase:** Live in production on OVH. Agent conversion system deployed. Distribution launched (MCP registry, Show HN, Reddit). No external paying customers yet.

---

## Quick Summary for New Agents

Provenance Data Grid (PDG) is a compliance screening and entity intelligence API for AI agents and developers. It aggregates free public data sources (OFAC, LEIE, FINRA, FDA, NPPES, SEC, SAM, state SOS) into reliable, fast, normalized endpoints. All endpoints are live and serving traffic on OVH via Cloudflare Tunnel.

**To start working:** Read CLAUDE.md first, then this file, then BUILD_PLAN.md sections 1-4.

**Working directory:** `/main/Non-NEP-projects/fleet/`
**Production URL:** `https://pdg.neprovenance.com`

---

## What's Built

### Infrastructure
| Component | Status | Notes |
|---|---|---|
| FastAPI app | Live | `app.py`, port 8402 |
| Payment middleware | Live | API key → x402 → free tier (100/day) → enriched 402 |
| Free tier | Live | 100 calls/day per IP per endpoint group (`core/free_tier.py`) |
| API key billing | Live | Stripe credit packs, `pdg_*` keys, 3 plans ($5/$40/$300) |
| Free trial keys | Live | 100 credits per email via `POST /billing/trial` |
| x402 payments | Live | USDC on Base via CDP facilitator |
| Rate limiting | Live | 60 req/min per IP per endpoint |
| Caching (fresh + stale) | Live | In-memory TTL + stale fallback on upstream failure |
| Upstream health tracking | Live | `/health` shows status of all upstream sources |
| Dashboard | Live | `/dashboard` — traffic, revenue, uptime, status codes |
| MCP server | Live | 23 tools, `mcp_server/server.py`, mounted at `/mcp` |
| Health monitor | Live | `scripts/health_monitor.py`, checks every 60s, logs to DB |
| Builder code tollkit | Done | ERC-8021, Polymarket support |
| Landing page | Live | `static/index.html` at `/` |
| OVH deployment | Live | systemd, Cloudflare Tunnel, auto-restart |

### Local Data
| Table | Records | Source | Status |
|---|---|---|---|
| `fleet.nppes_providers` | 9,891,116 | CMS NPPES Nov 2026 | Loaded |
| `fleet.ofac_sdn` | 19,596 | US Treasury OFAC SDN | Loaded |
| `fleet.oig_leie` | 84,224 | OIG LEIE exclusions | Loaded |
| `fleet.sec_companies` | 7,993 | SEC EDGAR tickers | Loaded |
| `fleet.sam_entities` | 30+ | SAM.gov | Partial |
| `fleet.api_keys` | 55+ | Billing system | Active |
| NE Provenance (read-only) | 4,746,447 | Public schema | Existing |

### All Endpoints

**Compliance & Entity (the moat):**
| Endpoint | Source | Price |
|---|---|---|
| `GET /compliance/screen?name=` | OFAC + LEIE + SAM compound | $0.015 |
| `GET /sanctions/screen?name=` | Local OFAC SDN (19.6K) | $0.005 |
| `GET /broker/search?name=` | FINRA BrokerCheck API | $0.005 |
| `GET /recall/search?type=&q=` | FDA openFDA (drug + device) | $0.005 |
| `GET /provider/search` | Local NPPES (9.89M) | $0.005 |
| `GET /provider/at-address` | Local NPPES | $0.005 |
| `GET /company/{cik}` | SEC EDGAR API | $0.005 |
| `GET /company/{cik}/financials` | SEC EDGAR XBRL | $0.008 |
| `GET /entity/search?name=` | SEC + NPPES + 5 state SOS | $0.005 |
| `GET /entity/federal?name=` | Local SAM.gov | $0.005 |

**Market & Price Data:**
| Endpoint | Source | Price |
|---|---|---|
| `GET /price/crypto/{symbol}` | CoinGecko | $0.002 |
| `GET /price/crypto` (top list) | CoinGecko | $0.002 |
| `GET /price/stock/{ticker}` | Yahoo Finance | $0.003 |
| `GET /market/search?q=` | Polymarket Gamma API | $0.003 |
| `GET /market/quote/{id}` | Polymarket Gamma API | $0.002 |

**Weather, News, Web:**
| Endpoint | Source | Price |
|---|---|---|
| `GET /weather/{coords}` | Open-Meteo | $0.002 |
| `GET /weather-us/{coords}` | Weather.gov NWS | $0.002 |
| `GET /news/search?q=` | Google News RSS | $0.003 |
| `GET /news/headlines?topic=` | Google News RSS | $0.003 |
| `GET /news/trending` | GDELT | $0.003 |
| `GET /web/extract?url=` | readability + markdownify | $0.002 |
| `POST /web/extract-batch` | readability (parallel) | $0.008 |
| `GET /web/search?q=` | Brave Search | $0.003 |

**Chain & Property:**
| Endpoint | Source | Price |
|---|---|---|
| `GET /chain/balance/{addr}` | Base RPC | $0.002 |
| `GET /chain/gas` | Base RPC | $0.002 |
| `GET /chain/tx/{hash}` | Base RPC | $0.003 |
| `GET /address/lookup` | NE Provenance | $0.005 |
| `GET /address/enrich` | Multi-source | $0.008 |

**System (free):** `/health`, `/metrics`, `/dashboard`, `/billing/*`

---

## Production Stats (as of 2026-11-29)

- **Uptime:** 99.67% overall (since Nov 20)
- **Traffic (last 65h window):** 43,000+ requests
- **Free tier usage:** 12,583 calls served free
- **Auto-provisioned trial keys:** 47 (mostly CF edge IPs — fixed with CF-Connecting-IP)
- **Instant trial keys:** 3
- **API key usage:** 1 external IP used 9 credits (first real non-test usage)
- **x402 payments:** 0
- **Stripe revenue:** $10 (Mike's test purchase — 2x Starter packs)
- **External paying customers:** 0

---

## Distribution

- **PyPI:** `pdg-mcp` v0.2.2, `pdg-langchain` v0.1.0
- **GitHub:** https://github.com/Lukes444/provenance-data-grid
- **Official MCP Registry:** Published (io.github.Lukes444/provenance-data-grid)
- **Glama.ai:** Approved, 83% discovery score (auto-updated from registry)
- **awesome-mcp-servers:** PR submitted (#21190)
- **Show HN:** Posted 2026-11-29
- **r/LangChain:** Posted 2026-11-29
- **r/LocalLLaMA:** Not yet (need posting access)

---

## What's Next

1. Monitor Show HN and Reddit posts for engagement — reply fast
2. Check if awesome-mcp-servers PR gets merged
3. Investigate Cursor MCP Marketplace and Windsurf Marketplace submissions
4. Post to r/LocalLLaMA when access available
5. Track first external paying customer
6. See `docs/STRATEGY.md` for full competitive analysis and action plan

---

## Key Files for New Agents

| File | What It Is | When to Read |
|---|---|---|
| `CLAUDE.md` | Agent instructions, critical rules, architecture | Always first |
| `docs/STATE.md` | This file — current status | After CLAUDE.md |
| `docs/BUILD_PLAN.md` | Full plan, pricing, strategy, revenue model | Before major changes |
| `docs/OWNER_SETUP_GUIDE.md` | Mike's registration checklist | When Mike has questions |
| `config/services.yaml` | Pricing, cache TTLs, feature flags | Before changing config |
| `app.py` | Main FastAPI application | To understand routing |
| `core/` | Config, caching, metrics, rate limiting, middleware, fallback | Infrastructure |
| `services/` | Service modules with routers and upstream clients | Adding/fixing endpoints |
| `mcp_server/server.py` | MCP server with 23 tools | Agent discovery changes |
| `scripts/` | Loaders, deploy, health monitor, start | Operations |
