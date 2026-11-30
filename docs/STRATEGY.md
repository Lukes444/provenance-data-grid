# PDG — Distribution & Revenue Strategy

**Written:** 2026-11-29
**Status:** Active. Execute items in priority order.

---

## Situation

Product is built and live. 28 endpoints, agent-native onboarding (auto-provisioned trial keys, zero-friction 402 responses), 99.67% uptime. Zero paying customers. The bottleneck is distribution, not product.

## Competitive Landscape

PDG is NOT the only compliance MCP server. The field has gotten crowded:

| Competitor | Data Sources | Pricing | Threat |
|---|---|---|---|
| **CompliAPI** | OFAC, EU, UK, UN, PEP, crypto wallets | Free 1K/mo or x402 $0.01/call | HIGH — MCP + Claude Code plugin + x402, on Glama + Smithery |
| **VerifyGrid** | OFAC, OIG, SAM, NPI, FINRA, SEC, FMCSA | Undisclosed | HIGH — closest breadth to PDG, already on awesome-mcp-servers |
| **DataNexus** | NPI, FINRA, SAM + 50 security/CVE tools | Free (MIT) | MEDIUM — no OFAC, broad but shallow on compliance |
| **ReefAPI** | OFAC + 183 data engines | ~$0.0015/credit | LOW — no MCP |
| **sanctions.io** | OFAC, PEP, global sanctions | $1,299/yr minimum | LOW — enterprise-only, no agent interface |

**PDG's actual moat:**
- Widest compliance bundle in one API (OFAC + LEIE + FINRA + FDA + NPI + SEC + state SOS)
- Local databases (9.89M NPI, 84K LEIE, 19.6K OFAC) — works when government APIs are down
- Cheapest compound screen ($0.015 for OFAC+LEIE+SAM in one call)
- Breadth beyond compliance (market data, weather, web, chain) — one config for everything

**PDG's weaknesses:**
- Not on the official MCP registry (competitors are)
- Not on awesome-mcp-servers (VerifyGrid is)
- Not on Cursor/Windsurf marketplaces
- Show HN and Reddit posts still unposted
- Does not appear in Google searches for "OFAC API"

## Key Insight: Agents Don't Discover — Developers Do

No agent auto-discovers tools from the internet. A human always configures the initial MCP connection. The funnel is:

**Developer discovers PDG → Developer adds to agent config → Agent uses PDG → Agent hits paywall → Agent converts to paid**

We've optimized the last two steps (auto-provision keys, agent-native 402s, free-tier fallback). The bottleneck is steps 1-2: developer discovery and configuration.

## Payment Reality

x402 is dead as a revenue driver. Visa/Artemis analysis: 94.5% decline from peak, real agentic volume ~$50K/week globally across ALL services. After stripping wash trading, only 0.6-7.5% is genuinely agentic.

The realistic payment path: **developer buys API key credits via Stripe, configures key in agent environment.** This is 99%+ of real agent API usage today. Keep x402 middleware for credibility but don't invest more time in it.

---

## Action Plan

### Priority 1: Distribution (this week)

These are free or near-free actions that put PDG where developers look.

**1.1 Publish to official MCP registry**
- URL: registry.modelcontextprotocol.io
- Uses `mcp-publisher` CLI with a `server.json` manifest
- Auto-propagates to Glama, mcp.directory, PulseMCP
- Status: NOT DONE — highest leverage technical task

**1.2 PR to punkpeye/awesome-mcp-servers**
- GitHub: github.com/punkpeye/awesome-mcp-servers
- VerifyGrid already submitted. We haven't.
- High SEO value from GitHub search
- Status: NOT DONE

**1.3 Submit to mcp.so**
- Free submission, 20K+ listed servers
- Good for Cline users
- Status: NOT DONE

**1.4 Investigate Cursor MCP Marketplace**
- One-click install from IDE. 30+ launch partners.
- This is the real app store for developer-agents.
- Status: NOT STARTED — research submission process

**1.5 Investigate Windsurf Marketplace**
- Visual browsing/install UI
- Status: NOT STARTED

**1.6 Post Show HN**
- Draft ready: `marketing/show_hn.md`
- Update to emphasize breadth + local databases + MCP
- Status: WRITTEN, NOT POSTED

**1.7 Post Reddit (r/LangChain, r/LocalLLaMA)**
- Drafts ready: `marketing/reddit_post.md`
- Status: WRITTEN, NOT POSTED

### Priority 2: Higher-Value Endpoints (this week)

Build compound workflow endpoints that justify higher prices and work as single MCP tools.

**2.1 `/workflow/vendor-check`**
- Input: name, optional state
- Runs: OFAC + LEIE + state SOS + SAM.gov in parallel
- Returns: risk tier (CLEAR / REVIEW / FLAGGED), matches from each source
- Price: $0.03/call
- MCP tool name: `compliance_vendor_check`

**2.2 `/workflow/provider-verify`**
- Input: NPI or name+state
- Runs: NPI lookup + LEIE exclusion check
- Returns: provider info + exclusion status (ACTIVE / EXCLUDED)
- Price: $0.02/call
- MCP tool name: `compliance_provider_verify`

### Priority 3: Competitive Positioning

**3.1 Update marketing copy to emphasize:**
- "6 compliance databases, 1 API" (not "28 endpoints")
- "Local databases — works when government APIs are down"
- "Only MCP server combining compliance + market + web data"
- "$0.005/call, no contracts, no minimums"

**3.2 Study CompliAPI and VerifyGrid in detail**
- What's their actual uptime? Do they have local data or wrap live APIs?
- What's their MCP tool count and quality?
- Where are they listed that we aren't?

### Not Doing

- More framework wrappers (CrewAI, AutoGen) — HTTP + MCP covers everything
- More x402 investment — $50K/week total market, declining
- Webhook/monitoring features — human-dependent, complex
- Agent marketplace/platform — different company
- Batch endpoints — agents already parallelize
- Watchlist subscriptions — weeks of work, needs human setup

---

## Revenue Model (Updated)

| Channel | Mechanism | Expected Revenue |
|---|---|---|
| Free tier (100/day) | Funnel top, no revenue | $0 |
| Auto-provisioned trial keys | Conversion tool, no revenue | $0 |
| Instant trial keys | Conversion tool, no revenue | $0 |
| **API key credit packs** | **Stripe checkout, $5-$300** | **Primary revenue path** |
| x402 payments | On-chain USDC | Negligible (keep for credibility) |

Target: First external paying customer by mid-December 2026.

---

## Metrics to Track

- Trial keys issued (instant + email) per day
- Trial keys that make 10+ API calls (engaged users)
- Trial keys that exhaust credits (conversion candidates)
- Credit pack purchases
- MCP directory listing positions
- Show HN / Reddit post engagement
