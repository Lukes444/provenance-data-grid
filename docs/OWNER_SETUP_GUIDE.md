# Owner Setup Guide — What Mike Needs to Do

Everything here is a manual registration, account opening, or application that only you can do. Agents cannot create accounts or accept terms.

**Estimated total time: 2-3 hours.** Items are in strict priority order — do them top to bottom.

---

## CRITICAL PATH: Items 1-2 turn on revenue and discovery

Without these, Fleet runs but earns nothing and no agent can find us. **~15 minutes total.**

### 1. Coinbase Developer Platform (CDP) — API Key + RPC
**This is the only account you need. It unlocks x402 payments, chain reads, AND auto-discovery.**
- **Go to:** https://portal.cdp.coinbase.com
- **Do:** Sign up (free, separate from your personal Coinbase account, no business verification needed). Create a project. Then:
  - **API Keys page:** Generate a Secret API key. Download it. This is your CDP API key + secret.
  - **RPC Endpoints:** Get your Base RPC URL (looks like `https://api.developer.coinbase.com/rpc/v1/base/YOUR_KEY`). Also grab Ethereum mainnet if available.
- **Record:** CDP API key ID, CDP API key secret, Base RPC URL, ETH RPC URL
- **Why first:** The CDP key enables x402 payment verification via the CDP facilitator. It also gives you the RPC endpoints for chain reads (#1 demand category). The moment a paid call settles, Agentic.Market (480K+ agents) auto-indexes our service.
- **Cost:** Free
- **Time:** 10 minutes
- **Note:** You do NOT need a Coinbase Business or Prime account. The CDP Portal is its own signup. Your personal Coinbase account is unrelated.

### 2. Settlement Wallet Address
**Where your USDC revenue goes. Any wallet you control works.**
- **Options (pick one):**
  - **Your personal Coinbase Base deposit address** — simplest. Find it in your Coinbase app: USDC → Receive → select Base network → copy the 0x address
  - **A separate self-custody wallet** (MetaMask, Rabby) for more control
- **Record:** The 0x... wallet address
- **Why any wallet works:** The x402 docs confirm: "Sellers receive at any address they control — including CDP wallets, Coinbase Business, Prime, or a self-custody wallet."
- **Time:** 2 minutes

**After completing items 1-2:** Create the `.env` file (template at bottom) and tell me. I'll wire up x402 payments, deploy to OVH, and we'll be live and earning.

---

## HIGH VALUE: Items 4-6 expand what we can sell

### 4. Brave Search API Key
**Unlocks web search — the #2 demand category (7,358 unique payers).**
- **Go to:** https://api.search.brave.com
- **Do:** Sign up. Free tier gives $5/month credit (~1,000 queries). Credit card required on file.
- **Record:** API key
- **Cost:** Free ($5/month credit auto-applied). Extra queries cost ~$5 per 1,000.
- **Time:** 5 minutes

### 5. SAM.gov Account + API Key
**Unlocks 876,000 federal contractor/grantee records with HUBZone, 8(a), WOSB certifications.**
- **Go to:** https://sam.gov — create an account (or log in if you have one)
- **Then:** Profile → API Key section → generate a public API key
- **Record:** API key (add to `.env` as `SAM_GOV_API_KEY`)
- **Why:** Federal entity data with set-aside certifications is unique — nobody else serves this on x402. Also directly feeds Workstream A (fraud finding).
- **Cost:** Free
- **Time:** 10 minutes

### 6. California CALICO API Key
**Unlocks California — the largest state by business entity count.**
- **Go to:** https://calicodev.sos.ca.gov
- **Do:** Register, go to APIs section, get a subscription key
- **Record:** API subscription key
- **Why:** We already cover NY, PA, CT, CO, OR via free Socrata APIs. Adding CA covers the most-searched state.
- **Cost:** Free
- **Time:** 10 minutes

---

## BUILDER CODES: Items 7-10 add passive revenue streams

These earn attribution fees on transactions. Register once, earn forever.

### 7. Base Builder Code
- **Go to:** https://dashboard.base.org
- **Do:** Create a project → Settings → Project Settings → Builder Code
- **Record:** Builder code (looks like `bc_b7k3p9da`)
- **Earns:** Retroactive grants (1-5 ETH per cohort) + share of 2 ETH weekly pool
- **Cost:** Free
- **Time:** 5 minutes

### 8. Kalshi Builder Code
- **Go to:** https://kalshi.com/builders
- **Do:** Apply. Description: "Building x402-paywalled prediction market data tools and an MCP server for AI agents to query Kalshi markets. Integrating DFlow for order routing with builder code attribution."
- **Record:** Builder code + API key (once approved)
- **Earns:** Up to 30% of trading fees from orders routed through our tools
- **Cost:** Free
- **Time:** 10 minutes to apply (approval may take days)

### 9. Polymarket Builder Code
- **Go to:** https://polymarket.com/settings?tab=builder
- **Do:** Create builder profile → "Create New" for API keys
- **Record:** Builder code (bytes32) + API key + API secret
- **Earns:** Up to 1% taker / 0.5% maker fees, paid daily in USDC
- **Cost:** Free
- **Time:** 5 minutes

### 10. Hyperliquid Builder Code (optional)
- **What:** On-chain registration. Requires 100 USDC in Hyperliquid perps account.
- **Earns:** Up to 0.1% on perps, 1% on spot. Top builders earned $90M+ total.
- **Decision:** Worth it if you plan to build trading tools. Skip if minimizing upfront spend — can add later.
- **Cost:** 100 USDC (minimum balance, not spent)
- **Time:** 15 minutes

---

## GRANTS: Items 11-13 are free money (apply to all)

No working prototype required. Apply now — worst case is a "no."

### 11. Kalshi Builder Grant — up to $10,000 USDC
- **Go to:** https://superteam.fun/earn/grants/kalshi-grants/
- **Write:** "Building an x402-paywalled data aggregator serving 27 endpoints to AI agents: prediction market intelligence (Kalshi + Polymarket cross-platform), entity verification across 10+ US data sources, sanctions screening (OFAC SDN), healthcare provider lookup (9.89M NPPES records), SEC company financials, weather, news, and crypto/stock prices. All Kalshi orders carry builder code attribution. Solo developer with production data infrastructure (NE Provenance, PostgreSQL, 27M+ queryable records)."
- **Time:** 15 minutes

### 12. Polymarket Builder Grant — from $2.5M+ pool
- **Go to:** https://www.web3grant.com/grants/polymarket-builders-program
- **Write:** Similar, emphasizing Polymarket: "Building agent-native market data tools with Polymarket builder code integration. MCP server for Claude and ChatGPT agents. Cross-platform comparison of Polymarket vs Kalshi for same events. 27 x402 endpoints live, 9.89M healthcare providers, OFAC screening, SEC financials."
- **Time:** 15 minutes

### 13. Base Builder Grant — up to $5,000 + go-to-market support
- **Go to:** https://www.web3grant.com/guides/base-grants
- **Write:** "Suite of 27 x402-paywalled data services on Base serving the top 4 agent demand categories. All transactions use ERC-8021 attribution. Local databases hold 9.89M healthcare providers, 19.6K OFAC sanctions entries, 8K SEC companies. Live API aggregation across 5 state SOS databases (12.4M entities), CoinGecko, Yahoo Finance, Open-Meteo, Weather.gov, Google News, GDELT, Polymarket. Proprietary property data for 4.7M parcels via NE Provenance."
- **Time:** 15 minutes

---

## LATER: Items 14-15 (after x402 is live)

### 14. Stripe Agentic Commerce Catalog
- **Go to:** Stripe Dashboard → Agentic Commerce
- **Do:** Upload service catalog for fiat-paying agents
- **When:** After x402 services are live and tested

### 15. Cloudflare Tunnel (or use existing setup)
- **Go to:** https://dash.cloudflare.com
- **Do:** Set up a tunnel pointing to OVH port 8402
- **When:** At deployment time. If you already use Cloudflare for NEP, we can add Fleet as another tunnel on the same account.

---

## The .env File

After completing registrations, create `/main/Non-NEP-projects/fleet/.env`:

```
# === CRITICAL PATH (items 1-2) ===
# From portal.cdp.coinbase.com > API Keys
COINBASE_CDP_API_KEY=
COINBASE_CDP_API_SECRET=
# From portal.cdp.coinbase.com > RPC Endpoints
BASE_RPC_URL=
ETH_RPC_URL=
# Your Coinbase USDC deposit address (Base network) or any 0x wallet
SETTLEMENT_WALLET_ADDRESS=

# === HIGH VALUE (items 4-6) ===
BRAVE_SEARCH_API_KEY=
SAM_GOV_API_KEY=
# CALICO_API_KEY=  (add when received)

# === BUILDER CODES (items 7-10) ===
BASE_BUILDER_CODE=
KALSHI_BUILDER_CODE=
POLYMARKET_BUILDER_CODE=
POLYMARKET_API_KEY=
POLYMARKET_API_SECRET=
HYPERLIQUID_BUILDER_CODE=

# === KALSHI (after approval) ===
KALSHI_API_KEY=
KALSHI_API_SECRET=

# === SERVER (don't change) ===
HOST=0.0.0.0
PORT=8402
LOG_LEVEL=info
FLEET_DB_SCHEMA=fleet
USDC_CONTRACT_BASE=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913
```

**Don't put this file in git.** It's in `.gitignore`.

You don't need ALL keys to start. Items 1-3 alone are enough to go live with x402 payments on 20+ working endpoints. Add the rest as you get them — each one lights up more functionality.

---

## Quick Reference: What Each Registration Unlocks

| Item | What It Unlocks | Revenue Type |
|---|---|---|
| CDP Portal (API key + RPC) | x402 payments + chain reads + Agentic.Market discovery | Per-call USDC |
| Settlement wallet | Where revenue goes | — |
| Brave Search API | Web search (1 endpoint, #2 demand category) | Per-call USDC |
| SAM.gov API key | Federal entity data (876K contractors) | Per-call USDC |
| CA CALICO key | California business entity lookups | Per-call USDC |
| Base builder code | Attribution on every Base transaction | ETH grants/rewards |
| Kalshi builder code | 30% of trading fees from routed orders | USDC fee share |
| Polymarket builder code | Up to 1% of matched trade volume | Daily USDC |
| Hyperliquid builder code | 0.1% perps / 1% spot fees | On-chain fees |
| Kalshi grant | Up to $10K one-time | USDC grant |
| Polymarket grant | From $2.5M pool | Grant |
| Base grant | Up to $5K + marketing | Grant + support |
