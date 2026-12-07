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

## Production Stats (as of 2026-12-07)

- **Uptime:** 99.67% overall (since Nov 20)
- **Traffic (week 1):** 72,000+ requests, 12K free-tier served, 42K 402 responses
- **x402 paid calls:** 9 (self-test to trigger Bazaar indexing)
- **Stripe revenue:** $10 (Mike's test purchase — 2x Starter packs)
- **External paying customers:** 0

---

## Distribution (as of 2026-12-07)

| Channel | Status |
|---|---|
| PyPI (`pdg-mcp` v0.2.2) | LISTED |
| GitHub | LISTED |
| Official MCP Registry (v0.2.2) | LISTED |
| Glama.ai (83% discovery score) | LISTED |
| **Coinbase x402 Bazaar** | **LISTED — 13+ endpoints indexed** |
| **Cursor/Grok Directory** | **LISTED** |
| MCPfinder | Auto-indexed from registry |
| awesome-mcp-servers PR (#21190) | Submitted |
| Show HN / r/LangChain | Posted 2026-11-29 |
| **OpenAI Plugin Directory** | **Ready — needs demo video + submit** |
| **AWS Marketplace** | **Code ready — blocked on AWS Partner Central permissions (support ticket)** |
| Smithery | Dead (shut down Oct 2026) |
| Monid | Not a seller platform |

## Discovery Files Deployed (2026-12-07)

| File | URL | Purpose |
|---|---|---|
| llms.txt (v2) | /llms.txt | LLM crawler discovery with blockquote summary |
| ARD manifest | /.well-known/ard.json | Google ARD spec, capabilities + representative queries |
| MCP Server Card | /.well-known/mcp.json | MCP v2.1 autonomous tool discovery |
| Agent Card (A2A) | /.well-known/agent-card.json | A2A protocol with 6 skills |
| JWKS | /.well-known/jwks.json | AWS Marketplace quote verification key |
| OpenAI challenge | /.well-known/openai-apps-challenge | Domain verification for OpenAI Plugin Directory |
| Link headers | Every response | ai-catalog, mcp-server-card, llms-txt relations |
| Privacy policy | /privacy | Required by OpenAI |
| Terms of service | /terms | Required by OpenAI |
| Support page | /support | Required by OpenAI |

## Conversion Improvements Deployed (2026-12-07)

- 402 response shortened (206 chars vs ~600), includes inline trial key
- Auto-trial key surfaced directly in 402 action block
- X-Credits-Remaining header + low-credit warning on API key calls
- MCP server auto-detects trial keys and 402 action blocks
- 25 MCP tool descriptions rewritten (agent SEO, readOnlyHint annotations)

---

## What's Next

### Mike's TODO
1. **OpenAI Plugin Directory:** Record 2-min demo video (see `docs/OPENAI_PLUGIN_SUBMISSION.md`), submit plugin ZIP, complete domain verification
2. **AWS Marketplace:** Waiting on support ticket for Partner Central SCP fix. When resolved: create Agentic Commerce product, get product ID, give to Claude to set in .env
3. **Coinbase Bazaar:** 13 endpoints indexed. Monitor for agent traffic.

### Code TODO
1. Build compound endpoints: `/compliance/full-screen`, `/compliance/batch`
2. Build A2A agent endpoint (`/a2a`) for task delegation
3. Investigate Windsurf marketplace submission
4. Consider Google Agent Registry (needs gcloud CLI auth)
5. See `docs/AGENTIC_MONETIZATION_STRATEGY.md` for full roadmap

---

## Key Files for New Agents

| File | What It Is | When to Read |
|---|---|---|
| `CLAUDE.md` | Agent instructions, critical rules, architecture | Always first |
| `docs/STATE.md` | This file — current status | After CLAUDE.md |
| `docs/AGENTIC_MONETIZATION_STRATEGY.md` | Agentic economy strategy, conversion leaks, research | For monetization work |
| `docs/OPENAI_PLUGIN_SUBMISSION.md` | OpenAI Plugin Directory submission checklist | When submitting plugin |
| `docs/BUILD_PLAN.md` | Full plan, pricing, strategy, revenue model | Before major changes |
| `config/services.yaml` | Pricing, cache TTLs, feature flags | Before changing config |
| `app.py` | Main FastAPI application + discovery endpoints | To understand routing |
| `core/x402_middleware.py` | Payment middleware (API key, x402, free tier, AWS) | Payment flow changes |
| `mcp_server/server.py` | MCP server with 25 tools (agent-SEO optimized) | Agent discovery changes |
| `openai-plugin/` | OpenAI Plugin Directory package | Plugin submission |
