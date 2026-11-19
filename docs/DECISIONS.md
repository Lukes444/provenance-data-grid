# Fleet — Decision Log

## 2026-11-19: Project Direction

**Decision:** Build five x402-paywalled data services targeting the top 4 agent demand categories, plus builder code integrations on 4 platforms.

**Rationale:** x402 market data shows clear demand hierarchy: chain reads (19,704 payers), web search (7,358), company data (5,713), scraping (2,389). 79% of endpoints fail probes — reliability is the primary moat. Free upstream sources mean near-zero cost basis. Builder codes stack passive revenue on top of per-call revenue.

**Alternatives considered:**
- Proprietary data only (NE Provenance property lookups) — too niche, limits volume
- Inference routing (the BlockRun model) — proven but thin margins, commodity service
- Full prediction market trading platform — too complex, regulatory risk
- Just builder codes without services — flags without legs, minimal revenue

**What we chose:** Aggregation of freely available, high-demand data behind reliable x402 endpoints. "Bottled water" model. Proprietary NE Provenance data included as a bonus in entity verification, not as the core offering.

## 2026-11-19: Pricing Strategy

**Decision:** Price at $0.001-0.008 for simple reads, $0.005-0.01 for enriched data. Significantly below the $0.02 market anchor.

**Rationale:** x402 data shows agents actively price-compare. Highest-adoption services (19,704 payers for chain reads) charge $0.002-0.005. The $0.02 anchor is inflated by one provider with 10,662 endpoints. Volume beats margin at this scale — our cost per call is effectively zero.

## 2026-11-19: Tech Stack

**Decision:** Python (FastAPI + uvicorn), PostgreSQL for fleet schema, Cloudflare Tunnel for deployment.

**Rationale:** Matches existing skills and infrastructure (NE Provenance stack). FastAPI is async-native (important for concurrent upstream calls). PostgreSQL already running on the workstation. Cloudflare Tunnel is free and provides HTTPS + DDoS protection.

**Alternative considered:** Node.js/TypeScript (more common in x402 ecosystem, `@x402/express` middleware exists). Rejected because Python ecosystem is stronger for data aggregation and matches our existing tools.

## 2026-11-19: Hyperliquid Builder Code

**Decision:** Deferred to Mike. Requires 100 USDC on-chain deposit.

**Rationale:** Hyperliquid builders have earned $90.7M total, but it's heavily concentrated (top 2 earned 43%). The long tail averages ~$11.5K per builder. Worth doing if Mike has existing Hyperliquid activity; otherwise can wait until services are generating revenue.
