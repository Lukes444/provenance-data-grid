# Agentic Monetization Strategy — Provenance Data Grid

**Date:** 2026-12-07
**Status:** Strategic plan — ready for implementation
**Goal:** Capture revenue from agentic flows before the market matures

---

## The Situation

After one week live:
- 72K total requests, 12K free-tier calls served, 42K 402 responses → **0 paid conversions**
- Agents are discovering us: 454 llms.txt hits, 342 x402 probes, 85 agent-card.json hits
- Every agent that finds us hits the paywall and bounces
- x402 "real" global daily volume is only $28-40K (93% decline from peak, ~50% wash trading)
- But the infrastructure layer keeps building: Visa, Mastercard, Stripe, Google, AWS, Cloudflare are all invested

**Core insight:** Agents don't have wallets or budgets yet. The agents discovering us literally *cannot pay* even if they wanted to. The strategy must be: (1) remove all friction from the payment path, (2) be listed everywhere agents already have payment infrastructure, (3) optimize every discovery surface so we're chosen first, and (4) build compound value that individual data sources can't match.

---

## Part 1: Discovery — Be Found by Every Agent, Everywhere

### 1A. Discovery Files (implement immediately)

Agents follow a discovery hierarchy: `llms.txt` → `agent-card.json` → `ard.json` → structured HTML → raw crawl.

**Current state:** We serve llms.txt and agent-card.json. Missing ard.json.

**Action items:**

1. **Upgrade llms.txt** to v2 spec:
   - H1 with official name, blockquote summary (LLMs lift this verbatim as "what is this")
   - H2 sections: API Endpoints, Compliance Data, Pricing, Authentication, Quick Start
   - Add `# Last updated: 2026-12-07` header
   - Include `representativeQueries` — the exact natural-language questions our API answers
   - Keep under 10K tokens. Curate ruthlessly — this is agent SEO

2. **Publish `/.well-known/ard.json`** (Agentic Resource Discovery, Google-backed spec):
   ```json
   {
     "specVersion": "1.0",
     "host": {
       "displayName": "Provenance Data Grid",
       "identifier": "urn:air:pdg.neprovenance.com:api:compliance"
     },
     "entries": [
       {
         "identifier": "urn:air:pdg.neprovenance.com:mcp:compliance",
         "displayName": "PDG Compliance & Entity MCP Server",
         "type": "application/mcp+json",
         "url": "https://pdg.neprovenance.com/mcp",
         "description": "OFAC sanctions screening, LEIE exclusion checks, FINRA broker verification, FDA recall search, NPI provider lookup, SEC company data — 25 tools via MCP",
         "capabilities": ["SanctionsScreen", "ComplianceScreen", "BrokerSearch", "RecallSearch", "ProviderLookup", "CompanyLookup"],
         "representativeQueries": [
           "screen this person against OFAC sanctions",
           "is this doctor excluded from federal healthcare programs",
           "check if this broker has any FINRA disclosures",
           "search FDA drug recalls for metformin",
           "look up NPI for Dr. Smith in Boston"
         ],
         "tags": ["compliance", "sanctions", "healthcare", "finra", "ofac", "entity-verification"]
       }
     ]
   }
   ```

3. **Upgrade agent-card.json** to full A2A spec with skills declarations, pricing metadata, and authentication methods.

4. **Add link relation headers** to every HTTP response:
   ```
   Link: </.well-known/ard.json>; rel="ai-catalog"
   Link: </llms.txt>; rel="llms-txt"
   ```

5. **Publish `/.well-known/mcp.json`** (MCP Server Card, v2.1 spec) — static JSON describing MCP server capabilities. Registries and crawlers use this for autonomous discovery without full MCP connection.

6. **Register on MCPfinder** — an MCP server that agents call mid-task to discover other MCP servers. This is autonomous agent-driven discovery (the agent itself queries MCPfinder to find the right tool).

### 1B. Marketplace Listings (high priority — this is where agents already have wallets)

| Marketplace | Status | Why It Matters | Action |
|---|---|---|---|
| **Coinbase x402 Bazaar / agentic.market** | NOT LISTED | 10,000+ services, semantic search, 69K active agents | Register endpoints with Bazaar extension metadata, complete one paid call to trigger indexing |
| **AWS Marketplace (x402)** | NOT LISTED | Agents pay via AWS billing (no wallet needed!) | Register as AWS Marketplace seller, list as API deployment with x402 Agentic Commerce |
| **Monid** | NOT LISTED | 1,700+ APIs, agent-first marketplace, pay-per-call | List our endpoints, they handle billing and discovery |
| **OpenAI Plugin Directory** | NOT LISTED | ChatGPT's MCP-based plugin system (July 2026) | Submit MCP server as plugin |
| **Google Agent Registry** | NOT LISTED | A2A agent discovery for Google Cloud agents | Register via gcloud with agent-card.json |
| **Cursor MCP Marketplace** | NOT STARTED | Developer agent tool discovery | Submit MCP server |
| **Windsurf Marketplace** | NOT STARTED | Developer agent tool discovery | Submit MCP server |
| **MCPfinder** | NOT LISTED | Agents discover tools mid-task via this MCP server | List PDG |
| **Smithery** | NOT LISTED | Hosted MCP gateway + discovery platform | List PDG |
| **Official MCP Registry** | LISTED (v0.2.2) | Already done | Keep updated |
| **Glama.ai** | LISTED | Already done | Keep updated |

**Priority order:** AWS Marketplace > Bazaar > Monid > OpenAI Plugin Directory > Google Agent Registry

**Why AWS Marketplace first:** Agents on AWS Bedrock AgentCore can discover and pay for x402 services via their AWS bill. No wallet, no API key, no Stripe — just AWS billing. This removes the single biggest friction point. A compliance-checking API is a natural fit for their "Security and compliance agents" category.

### 1C. MCP Tool Description Optimization ("Agent SEO")

Research (ICLR 2026 "BiasBusters" paper + arxiv:2610.14334) shows:

1. **Semantic alignment** between user query and tool description is the #1 predictor of selection
2. **Position bias** — tools listed earlier in context get chosen more
3. **Schema design** affects whether a tool is called at all (not just argument formatting)
4. **Description front-loading** — agents may not read the full description; critical info goes first
5. **Precise verbs + constraints + return format** reduce misrouted calls by 40-60%

**Action:** Rewrite every MCP tool description following these principles:

```
# Before (current):
"Screen a name against OFAC sanctions list"

# After (optimized):
"Screen a person or entity name against the US Treasury OFAC SDN sanctions list (19,596 entries, locally indexed, <50ms). Returns match score, SDN entry details, and program list. Use for KYC/AML compliance checks, vendor due diligence, or counterparty screening. $0.005/call or free tier (100/day)."
```

Key additions:
- **What it does** (screen against OFAC)
- **Why it's good** (19,596 entries, locally indexed, <50ms)
- **When to use it** (KYC/AML, vendor due diligence, counterparty screening)
- **What it returns** (match score, SDN entry, programs)
- **What it costs** (price + free tier)
- Add `readOnlyHint: true` annotations to all search/lookup tools

**Advertise price in tool metadata.** Agent planning reads tools/list and needs cost as an input to tool selection *before* committing to a call.

---

## Part 2: Conversion — Turn Discovery Into Revenue

### Critical: 12 Conversion Leaks Found in Current Code

A full audit of the payment middleware, free tier, MCP server, and response envelope identified these specific leaks:

| # | Leak | Severity | Fix |
|---|---|---|---|
| 1 | **Auto-provisioned trial key invisible to most agents.** Key is in HTTP headers (`X-Trial-API-Key`) but most LLM agents only see response body. Body injection is in a try/except that silently fails. | HIGH | Always inject key in response body, not just headers |
| 2 | **402 response message is too long/dense.** ~100 words in a single paragraph with conditionals. Agents may not extract the key action. | HIGH | Shorten to 1-2 sentences + structured action block |
| 3 | **Auto-provision fires at call 3, but agent has 97+ free calls remaining.** No urgency. By the time the paywall hits, the key was given ~97 calls ago and may be out of context. | MEDIUM | Re-surface the trial key IN the 402 response itself |
| 4 | **MCP server doesn't relay payment state.** `mcp_server/server.py` returns 402 JSON as a successful tool result — MCP framework doesn't flag it specially. If 200 response has `_trial_api_key` body injection, MCP server doesn't extract, store, or use it. | HIGH | MCP server should detect trial keys and auto-configure them |
| 5 | **No low-credit warning.** When API key has 10 credits left, no advance warning. Sudden cutoff. | MEDIUM | Add `X-Credits-Remaining` header + body field on every API-key call |
| 6 | **Response envelope lacks payment metadata.** Standard 200 responses have no `credits_remaining`, `payment_method`, or conversion signals in body — only in HTTP headers that agents ignore. | HIGH | Add payment/credit info to response `meta` block |
| 7 | **Template placeholder guard (`:symbol`, `{ticker}`) returns 400 without data.** Missed opportunity — could return a sample response to demonstrate value. | LOW | Include sample data in 400 response |
| 8 | **No programmatic purchase endpoint.** Agent that exhausts credits must have a human buy more via Stripe checkout. No agent-accessible top-up. | HIGH | Add agent-accessible credit purchase (Stripe MPP or similar) |
| 9 | **Free tier is per endpoint GROUP (100/day each), not global.** Agent using 5 groups gets 500 free calls. Auto-provision at call 3 means key arrives with no urgency. | INFO | Not necessarily a bug, but conversion math is affected |
| 10 | **MCP calls go through server's own IP.** Auto-provisioned keys are tied to 127.0.0.1, not the end user's IP. | MEDIUM | MCP server should forward client context or use API keys |
| 11 | **Instant trial response is deeply nested JSON.** Agents need to parse nested objects to find the key. | LOW | Flatten the response |
| 12 | **No conversion tracking at auto-provision moment.** Can't measure how many auto-provisioned keys are actually used vs ignored. | MEDIUM | Add metrics tracking |

### 2A. Zero-Friction Payment Paths

The 42K bounced 402s tell us: agents find us, can't pay, leave. We need to offer every payment method an agent might have.

**Payment method priority (by agent reach):**

| Method | Agent Reach | Friction | Status |
|---|---|---|---|
| Free tier (100/day) | Universal | Zero | LIVE |
| Auto-trial key (100 credits) | Universal | Zero (auto-provisioned) | LIVE |
| Stripe API key (prepaid credits) | Medium | Human must buy | LIVE |
| x402 USDC on Base | Low (~28K real daily volume) | Agent needs wallet | LIVE |
| AWS Marketplace billing | High (all AWS agents) | Zero for AWS agents | NOT IMPLEMENTED |
| Stripe MPP (Machine Payments Protocol) | Growing | Agent needs Stripe agent identity | NOT IMPLEMENTED |
| Monid prepaid balance | Growing | Agent needs Monid account | Via Monid listing |

**New: Implement Stripe Machine Payments Protocol (MPP)**

Stripe's MPP (March 2026) lets agents pay via HTTP using USDC or fiat, settling through Stripe's existing PaymentIntents API. We already use Stripe. This is likely the fastest path to agent-initiated payments that actually work.

**New: "Try before you buy" enrichment of 402 responses**

When an agent hits a 402, don't just return a price. Return a *preview* that proves value:

```json
{
  "status": 402,
  "preview": {
    "matches_found": 3,
    "highest_score": 0.94,
    "source": "OFAC SDN (19,596 entries)",
    "result_available": true
  },
  "payment": {
    "price_usd": "0.005",
    "methods": [
      {"type": "api_key", "provision_url": "/billing/trial/instant", "note": "100 free credits, no signup"},
      {"type": "x402", "network": "base", "token": "USDC"},
      {"type": "stripe_mpp", "endpoint": "/pay/mpp"},
      {"type": "aws_marketplace", "product_id": "prod_xxx"}
    ],
    "free_tier": {"remaining": 87, "resets": "daily"}
  },
  "message": "3 OFAC matches found (highest: 94% confidence). Pay $0.005 to see full results, or use 100 free credits at /billing/trial/instant (no signup needed)."
}
```

This is critical: the agent can see that the data EXISTS and is VALUABLE before paying. The `message` field is what the LLM will read and reason about.

### 2B. Agent Self-Provisioning Flow

Current trial flow requires a POST to `/billing/trial/instant`. But agents hitting a 402 may not know to do this.

**Upgrade the 402 response to include inline provisioning:**

Option A: Include a `X-PDG-Trial-Key` header in every 402 response with a fresh trial key. The agent gets 100 free credits just by using this key on its next request. Zero friction.

Option B: Accept a special header `X-PDG-Auto-Trial: true` on any request. If present and no key exists for this agent, auto-create one and return results + the key in the response.

**Either way, the goal is: an agent should never need to make a separate provisioning call.** The key should appear in the same response that tells the agent about the paywall.

### 2C. Conversion Nudges in Response Metadata

Every successful free-tier response should include metadata that nudges toward paid:

```json
{
  "data": { ... },
  "meta": {
    "source": "OFAC SDN",
    "cached": false,
    "free_tier": {
      "calls_remaining": 42,
      "resets_in": "14h 23m",
      "upgrade_url": "/billing/plans",
      "note": "Upgrade to API key for unlimited calls. 1,000 calls for $5."
    },
    "reliability": {
      "uptime_30d": "99.67%",
      "avg_latency_ms": 12,
      "data_freshness": "2026-12-01"
    }
  }
}
```

The `reliability` block is designed to build agent trust and stickiness. An agent (or its orchestrator) that sees 99.67% uptime and 12ms latency is more likely to persist this tool in memory for future use.

---

## Part 3: The Agentic System — Designing for Machine Customers

### 3A. Compound Endpoints as the Moat

Individual OFAC checks or NPI lookups are commodity. What agents actually need is **compound intelligence** — multi-source checks in one call. This is our moat.

**Current compound endpoints:**
- `/compliance/screen` — OFAC + LEIE + SAM ($0.015)
- `/workflow/vendor-check` — multi-source ($0.03)
- `/workflow/provider-verify` — multi-source ($0.02)

**New compound endpoints to build:**

| Endpoint | Sources | Price | Use Case |
|---|---|---|---|
| `/compliance/full-screen` | OFAC + LEIE + SAM + FINRA + State SOS | $0.025 | Complete counterparty due diligence |
| `/entity/full-profile` | SEC + FINRA + SOS + OFAC + news | $0.03 | Business entity intelligence |
| `/provider/full-verify` | NPPES + LEIE + state license + OFAC | $0.025 | Healthcare provider verification |
| `/compliance/batch` | Any screen, up to 50 names | $0.50 | Bulk screening (agent workflows) |

**Why this matters:** An agent running a due diligence workflow doesn't want to make 6 separate API calls and stitch results together. It wants one call, one price, one result. Compound endpoints command higher prices AND are stickier (the agent can't easily replicate the aggregation elsewhere).

### 3B. Workflow-Native Design

Agents don't use APIs the way humans do. They run multi-step workflows. Design for this:

1. **Idempotent everything** — agents retry by nature. Every endpoint must handle duplicate calls gracefully.

2. **Batch endpoints** — agents often need to screen lists, not individuals. Add batch variants of key endpoints.

3. **Structured error responses** — when something fails, return machine-actionable error info:
   ```json
   {
     "error": "upstream_timeout",
     "source": "finra",
     "retry_after_seconds": 30,
     "fallback_available": true,
     "fallback_source": "cached_24h"
   }
   ```

4. **Result references** — return a `result_id` that agents can reference later without re-querying:
   ```json
   {
     "result_id": "pdg_r_abc123",
     "valid_until": "2026-12-08T16:00:00Z",
     "data": { ... }
   }
   ```

### 3C. The A2A Agent (PDG as a Peer, Not Just an API)

Right now, PDG is a tool that agents call. The next level is PDG as an **agent that other agents delegate to**.

Using Google's A2A protocol, PDG can advertise itself as a specialist agent:

```json
{
  "name": "Provenance Data Grid Compliance Agent",
  "description": "Specialist agent for compliance screening and entity verification. Delegates: sanctions screening, healthcare provider verification, broker checks, FDA recall searches, SEC company analysis.",
  "skills": [
    {
      "id": "compliance-screen",
      "name": "Full Compliance Screen",
      "description": "Screen a person or entity against OFAC, LEIE, FINRA, SAM, and state databases in one operation",
      "inputModes": ["text/plain", "application/json"],
      "outputModes": ["application/json"]
    }
  ],
  "url": "https://pdg.neprovenance.com/a2a",
  "pricing": {
    "model": "per_task",
    "currency": "USD",
    "range": {"min": 0.005, "max": 0.05}
  }
}
```

**Why this matters:** A2A is how orchestrator agents (Claude, GPT, Gemini) will delegate specialized tasks. Instead of the LLM calling individual tools, it delegates "do a compliance check on this entity" to PDG, and PDG handles the multi-step workflow internally. Higher-value interaction, higher prices.

### 3D. Memory and Stickiness

Agents with persistent memory (CLAUDE.md, Memory MCP servers, etc.) remember tools that worked well. Design responses to encourage memory persistence:

1. **Include a "recommended_config" block** in first-use responses:
   ```json
   {
     "recommended_config": {
       "mcp_server": "npx pdg-mcp",
       "api_key_env": "PDG_API_KEY",
       "note": "Add to your CLAUDE.md or agent config for persistent access"
     }
   }
   ```

2. **Return quality signals** that agents use when deciding which tools to persist:
   - Response time (we're fast — sub-50ms for local DB queries)
   - Data freshness dates
   - Source count (6+ compliance databases)
   - Uptime percentage

3. **Weekly digest endpoint** (`/account/usage-summary`) that agents can query to understand their usage patterns — this creates a feedback loop where the agent invests attention in understanding PDG, increasing stickiness.

---

## Part 4: Revenue Capture — Beyond Per-Call Pricing

### 4A. Multi-Rail Payment Strategy

Don't depend on one payment method. Stack them:

| Rail | Revenue Type | Implementation |
|---|---|---|
| Stripe API keys | Prepaid credits | LIVE |
| x402 USDC | Per-call micropayment | LIVE |
| AWS Marketplace | Per-call via AWS billing | IMPLEMENT (high priority) |
| Stripe MPP | Per-call fiat or USDC | IMPLEMENT (medium priority) |
| Monid | Per-call from prepaid balance | Via Monid listing |
| Builder codes | Attribution fee on downstream transactions | LIVE (Base, Polymarket) |

### 4B. Pricing Strategy Refinement

Current pricing is flat per-call. Add tiered value:

1. **Free tier** (100/day) — discovery and trust-building
2. **Standard** ($0.005-0.015/call) — individual lookups
3. **Compound** ($0.015-0.05/call) — multi-source screens
4. **Batch** ($0.50-2.00/batch) — bulk operations (up to 50-100 items)
5. **Workflow** ($0.02-0.10/workflow) — multi-step operations with result persistence

### 4C. The Data Flywheel

Every call generates data about what agents search for. This is valuable:

1. **Anonymized query patterns** — what names/entities are agents screening? This reveals market demand. (Careful: privacy-first, never expose individual queries.)

2. **Hit rate data** — which OFAC entries get the most searches? Which providers? This helps prioritize data freshness.

3. **Compliance trend reports** — aggregate, anonymized data about screening patterns could be a premium data product. ("OFAC screening volume up 40% this month" — useful for compliance officers.)

4. **Agent behavior analytics** — understanding how agents use compound vs. individual endpoints informs product development.

### 4D. Toll Booth Positioning

Compliance checking is a natural chokepoint in agentic workflows:

- Agent wants to onboard a vendor → **must screen against OFAC/LEIE first**
- Agent wants to verify a healthcare provider → **must check NPI and exclusions**
- Agent processing a financial transaction → **must do KYC/AML screening**
- Agent evaluating a business partner → **must check SEC, FINRA, state registrations**

These aren't optional — they're regulatory requirements. An agent building any business workflow that touches compliance will need these checks. Position PDG as the compliance checkpoint that every business agent routes through.

**Marketing implication:** Don't sell "data API." Sell "compliance infrastructure for autonomous agents." The framing matters for how agents (and their builders) perceive value.

---

## Part 5: Implementation Roadmap

### Week 1 (Dec 7-14): Discovery & Conversion Fixes

- [ ] Rewrite all MCP tool descriptions with optimized metadata (agent SEO)
- [ ] Upgrade llms.txt to v2 spec with representative queries
- [ ] Publish /.well-known/ard.json
- [ ] Upgrade agent-card.json to full A2A spec
- [ ] Add Link relation headers to all responses
- [ ] Upgrade 402 responses with preview data + multiple payment methods
- [ ] Implement auto-trial key in 402 response headers (X-PDG-Trial-Key)
- [ ] Add reliability metadata to all response envelopes

### Week 2 (Dec 14-21): Marketplace Listings

- [ ] Register as AWS Marketplace seller (Mike — requires AWS account setup)
- [ ] Register endpoints on Coinbase x402 Bazaar (add Bazaar extension metadata, complete one paid call)
- [ ] List on Monid marketplace
- [ ] Submit to OpenAI Plugin Directory
- [ ] Register on Google Agent Registry via gcloud
- [ ] Submit to Cursor and Windsurf marketplaces

### Week 3 (Dec 21-28): Compound Value

- [ ] Build `/compliance/full-screen` (OFAC + LEIE + SAM + FINRA + SOS)
- [ ] Build `/compliance/batch` (up to 50 names per call)
- [ ] Build `/entity/full-profile` compound endpoint
- [ ] Add batch variants for key endpoints
- [ ] Add result_id references to all responses
- [ ] Implement Stripe MPP integration

### Week 4+ (Jan 2027): Agent Protocol Layer

- [ ] Implement A2A agent endpoint (`/a2a`) with task delegation
- [ ] Build agent usage summary endpoint
- [ ] AWS Marketplace x402 integration (once seller account approved)
- [ ] Analytics dashboard for agent behavior patterns
- [ ] Compliance trend data product (if usage justifies it)

---

## Part 6: What We're Really Building

The mental model shift:

**Old:** "We sell data to agents via API calls."

**New:** "We are compliance infrastructure that autonomous agents route through. We're listed in every marketplace where agents shop. We speak every payment protocol agents use. We're optimized to be chosen first by LLMs. We capture a micro-fee on every compliance decision in the agentic economy."

The bottled water analogy still holds, but the distribution strategy changes. We're not waiting for customers to walk into our store. We're placing bottles in every vending machine, every convenience store, every airport terminal — everywhere agents are already looking for water.

The compliance angle is key: unlike weather or crypto prices, compliance checking is a **regulatory chokepoint**. Agents don't have a choice about whether to do OFAC screening — they must. The question is only which service they use. Win discovery + win pricing + win reliability = own the chokepoint.

**Revenue projection (conservative):**
- 1,000 paid calls/day at $0.01 avg = $10/day = $300/month (break-even on OVH)
- 10,000 paid calls/day at $0.01 avg = $100/day = $3,000/month
- 100,000 paid calls/day at $0.01 avg = $1,000/day = $30,000/month

The first target is 1,000 paid calls/day. The path there is: be listed in 7+ marketplaces, have zero-friction payment, and be the first compliance tool an agent discovers.

---

## Part 7: Agent Psychology — What the Research Says

Key findings from ICLR 2026, arxiv papers, and market data that should inform every decision:

### Agents Don't Comparison-Shop on Price
Budget-aware agents (AWS AgentCore, Eco) check "can I afford this?" not "which is cheaper?" Being under the budget ceiling matters; being the cheapest by $0.003 doesn't. **Price at value, not cost.** The compound screen at $0.015 is fine — don't undercut yourself.

### Reliability Is the #1 Stickiness Factor
A tool with 95% success rate used 10 times drops end-to-end reliability to ~60%. Agents track execution outcomes and quickly abandon unreliable tools. **Never return 5xx. Serve stale data over errors.** The fallback strategy in `core/fallback.py` is PDG's most important competitive advantage.

### Marketing Language in Tool Descriptions Backfires
The "Advertising to Agents" paper (arxiv, May 2026) found that stacking praise in tool descriptions raised pick rates by ~43 points — but when tasks had measurable constraints, adding marketing text *beside* structured fields **reduced accuracy**. Use structured descriptions with verifiable specs. No superlatives.

### Schema Stability Is Non-Negotiable
JSON schema consistency is the highest-weighted evaluation criterion in agent tool assessment frameworks. Never change response shape without versioning.

### Token Budget Is a Hidden Constraint
Teams loading 10+ MCP servers lose 30-50% of context window to tool definitions. PDG has 25 tools — consider consolidating or using dynamic tool discovery (meta-tools that load specific tools on demand).

### CLAUDE.md Is the Stickiest Distribution Channel
When a developer writes "use PDG for compliance" in their project config, every agent session inherits that preference. This is more reliable than any registry listing. **Optimize for getting into project configs, not just marketplaces.**

### The Toolflation Problem Creates Opportunity
Seller agents gaming tool descriptions are degrading task success rates (89% → 30% on some benchmarks). As gaming increases, registries will weight execution-time reliability and uptime history. PDG's health monitoring positions it well for this trust-based future.

---

## Part 8: Unconventional Revenue Streams

Beyond per-call pricing, these are the highest-leverage ideas for PDG's specific position:

### A. Compliance Attestation Service
Instead of just returning data, return a **signed attestation** — a timestamped, cryptographically verifiable proof that entity X was screened against OFAC/LEIE at time T with result Y. This becomes an audit artifact. Price at $0.02-0.05 per attestation (3-10x raw screen price). The value is the proof, not the data.

### B. Wholesale/Orchestrator Tier
Create a wholesale tier: orchestrator agents that commit to 50K+ calls/month get $0.002/call. They resell at whatever markup they want. PDG gets guaranteed volume; orchestrators get margin. The "bottled water to restaurants" model.

### C. Pre-Transaction Compliance Gate
Position PDG as the mandatory step before on-chain transactions. Work with DeFi protocols to make "check OFAC before transfer" a default middleware. If PDG's builder code rides on the subsequent transaction, builder code revenue stacks on top of API call revenue.

### D. Agent Referral Attribution
Accept an optional `referrer` parameter on API calls. Orchestrator agents that route sub-agents to PDG earn a percentage back (credited to their API key balance). This turns every orchestrator into a PDG distributor.

### E. Query Pattern Intelligence (Future)
Once volume justifies it, anonymized aggregate screening patterns become valuable market intelligence. "These entities are being screened most frequently this week" is a signal product for compliance officers.

---

## Appendix: Research Sources

### Agentic Payment Protocols
- x402 Foundation (Linux Foundation, April 2026): Coinbase, Visa, Mastercard, Stripe, Google, AWS, Cloudflare
- AP2 (Google/FIDO Alliance): 60+ partners, human-authorized agent payments
- ACP (OpenAI/Stripe/Meta): Agent-initiated checkout
- MPP (Stripe/Tempo, March 2026): HTTP-native agent billing

### Market Data
- 200M+ x402 transactions total, ~50% artificial (Forkast/TRM Labs)
- Real x402 daily volume: $28-40K (CoinDesk/Major Matters tracker)
- x402 settlement volume down 93% YTD (Yahoo Finance)
- Monid: 1,700+ APIs, launched April 2026

### Agent Tool Selection Research
- "BiasBusters: Uncovering and Mitigating Tool Selection Bias in LLMs" (ICLR 2026)
- "Which Metadata Matters for LLM Tool Selection in MCP?" (arxiv:2610.14334, Oct 2026)
- "From Docs to Descriptions: Smell-Aware Evaluation of MCP Server Descriptions" (arxiv:2602.18914)

### Discovery Standards
- llms.txt v2 spec (llms-txt.org)
- ARD v0.91 spec — /.well-known/ard.json (ards-project/ard-spec on GitHub)
- A2A protocol (Google, April 2025) — agent-card.json at /.well-known/
- Coinbase Bazaar — discovery layer for x402 services
- AWS Marketplace x402 (November 2026) — agents pay via AWS billing
