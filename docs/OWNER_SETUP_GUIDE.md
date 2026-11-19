# Owner Setup Guide — What Mike Needs to Do

Everything here is a manual registration, account opening, or application that only you can do. Agents cannot create accounts or accept terms.

Estimated total time: 2-3 hours. Can be done in one sitting.

---

## Priority 1: Builder Code Registrations (30 minutes)

These are the passive revenue flags. Register once, earn forever.

### 1. Base Builder Code
- **Go to:** https://dashboard.base.org
- **Do:** Create a project. Go to Settings > Project Settings > Builder Code. Copy the code (looks like `bc_b7k3p9da`).
- **Record:** Put the builder code in a secure note. You'll add it to the `.env` file later.
- **Cost:** Free
- **Time:** 5 minutes

### 2. Kalshi Builder Code
- **Go to:** https://kalshi.com/builders
- **Do:** Apply to the builders program. Describe the project: "Building x402-paywalled prediction market data tools and an MCP server for AI agents to query Kalshi markets. Planning to integrate DFlow for order routing."
- **Record:** Builder code and API key once approved.
- **Cost:** Free
- **Time:** 10 minutes to apply. Approval may take days.
- **Also:** Note whether you need to complete identity verification for the Kalshi account itself (trading access requires it).

### 3. Polymarket Builder Code
- **Go to:** https://polymarket.com/settings?tab=builder
- **Do:** Create a builder profile. Click "Create New" to generate API keys. Your profile gets a bytes32 builder code.
- **Record:** Builder code + API key + API secret.
- **Cost:** Free
- **Time:** 5 minutes

### 4. Hyperliquid Builder Code (optional — Mike decides)
- **What:** On-chain registration on Hyperliquid. Requires 100 USDC in your Hyperliquid perps account.
- **Do:** Deposit 100 USDC to Hyperliquid, then register a builder code on-chain.
- **Record:** Builder code string.
- **Cost:** 100 USDC (stays in your account, not spent — it's a minimum balance requirement)
- **Decision:** This is worth doing if you have any existing Hyperliquid activity or plan to build trading tools. The top Hyperliquid builders have earned $90M+ total. Skip if you want to minimize upfront spend.
- **Time:** 15 minutes if you already have USDC on an EVM chain.

---

## Priority 2: Coinbase Accounts (30 minutes)

These power the x402 payment infrastructure — the core revenue engine.

### 5. Coinbase Business Account
- **Go to:** https://business.coinbase.com
- **Do:** Sign up for a Coinbase Business account. This is the merchant account that receives x402 payments.
- **Then:** Go to Developer settings and create a CDP API key. You need the `rat#view` scope for x402 payment verification.
- **Record:** CDP API key + API secret.
- **Cost:** Free
- **Time:** 15 minutes (may require identity verification)

### 6. Coinbase Developer Platform Account
- **Go to:** https://portal.cdp.coinbase.com
- **Do:** Sign up. Create a project. Get a Base RPC endpoint URL. This is what our chain reads service uses to query the blockchain.
- **Record:** Base RPC URL (looks like `https://api.developer.coinbase.com/rpc/v1/base/YOUR_KEY`)
- **Also get:** Ethereum mainnet RPC URL if available on the same account.
- **Cost:** Free tier (rate-limited but sufficient for start)
- **Time:** 10 minutes

### 7. Settlement Wallet
- **What:** A Base wallet address where your x402 revenue (USDC) will be received.
- **Options:**
  - Use your Coinbase account's Base address (simplest — auto-converts to USD if desired)
  - Use a separate self-custody wallet (MetaMask, Rabby, etc.) for more control
- **Record:** The 0x... wallet address you choose.
- **Decision:** Coinbase wallet is simpler. Self-custody gives you more control but requires you to manage the wallet. For now, Coinbase is fine.
- **Time:** 5 minutes

---

## Priority 3: API Keys for Data Sources (15 minutes)

### 8. Brave Search API Key
- **Go to:** https://brave.com/search/api/
- **Do:** Sign up for the free tier. 2,000 queries/month free, then $0.003/query.
- **Record:** API key.
- **Cost:** Free (paid tier available if volume exceeds 2K/month — about $3/1000 queries)
- **Time:** 5 minutes

### 9. Cloudflare Account (for tunnel)
- **Go to:** https://dash.cloudflare.com/sign-up
- **Do:** Create a free account. You'll use Cloudflare Tunnel (free) to expose the API server to the internet with HTTPS and DDoS protection.
- **If you already have one:** Just note the account credentials.
- **Record:** Account login.
- **Cost:** Free
- **Time:** 5 minutes if new, 0 if existing

---

## Priority 4: Grant Applications (45 minutes)

Free money. No prototype required for any of these. Apply to all of them.

### 10. Kalshi Builder Grant
- **Go to:** https://superteam.fun/earn/grants/kalshi-grants/
- **Amount:** Up to $10,000 USDC
- **Write:** "Building an x402-paywalled prediction market data aggregator and MCP server that lets AI agents query Kalshi and Polymarket markets from a single endpoint. Includes market search, real-time quotes, order book depth, and cross-platform arbitrage spread detection. All orders routed through Kalshi builder codes for volume attribution. Solo developer with existing data infrastructure (NE Provenance property intelligence platform, PostgreSQL, Python)."
- **Time:** 15 minutes

### 11. Polymarket Builder Grant
- **Go to:** https://www.web3grant.com/grants/polymarket-builders-program
- **Write:** Similar to above, emphasizing Polymarket integration: "Building agent-native market data tools with builder code integration. MCP server for Claude and ChatGPT agents to discover and query Polymarket data. Cross-platform intelligence comparing Polymarket and Kalshi for the same events."
- **Time:** 15 minutes

### 12. Base Builder Grant
- **Go to:** https://www.web3grant.com/guides/base-grants (find current application link)
- **Amount:** Up to $5,000 + go-to-market support
- **Write:** "Building a suite of x402-paywalled data services on Base: chain reads, web extraction, entity verification, market data, and prediction market intelligence. All transactions use ERC-8021 builder code attribution. 25 endpoints serving the top 4 categories of agent data demand. Infrastructure includes multi-chain RPC proxy, US business verification aggregating state SOS APIs and SAM.gov, and prediction market cross-platform analytics."
- **Time:** 15 minutes

---

## Priority 5: Stripe (10 minutes, only if Stripe account exists)

### 13. Stripe Agentic Commerce Catalog
- **Go to:** Stripe Dashboard > Agentic Commerce (or https://docs.stripe.com/agentic-commerce for setup guide)
- **Do:** Upload your service catalog. This lets fiat-paying agents discover your services through Stripe's Agentic Commerce Protocol.
- **Services to list:** The same 5 services (chain reads, web extract, entity verification, market data, prediction markets) with descriptions and pricing.
- **Time:** 10 minutes
- **Note:** This can wait until after the x402 services are live and tested.

---

## After Registration: What to Send Back

Once you've completed the registrations, create a `.env` file at `/main/Non-NEP-projects/fleet/.env` with all the values. Use this template:

```
# Builder Codes
BASE_BUILDER_CODE=
KALSHI_BUILDER_CODE=
POLYMARKET_BUILDER_CODE=
HYPERLIQUID_BUILDER_CODE=

# Coinbase
COINBASE_CDP_API_KEY=
COINBASE_CDP_API_SECRET=
BASE_RPC_URL=
ETH_RPC_URL=

# Settlement
SETTLEMENT_WALLET_ADDRESS=

# Data Source Keys
BRAVE_SEARCH_API_KEY=
KALSHI_API_KEY=
POLYMARKET_API_KEY=
POLYMARKET_API_SECRET=

# Service Config
HOST=0.0.0.0
PORT=8402
LOG_LEVEL=info
FLEET_DB_SCHEMA=fleet
```

Don't put this file in git. It's already in `.gitignore`.

---

## Quick Reference: What Each Registration Earns

| Registration | What You Earn | How |
|---|---|---|
| Base builder code | 1-5 ETH retroactive grants, share of 2 ETH weekly pool | Auto-attributed on every Base transaction |
| Kalshi builder code | Up to 30% of trading fees + custom platform fees | Attached to every Kalshi order via DFlow |
| Polymarket builder code | Up to 1% taker / 0.5% maker fees, daily USDC | Attached to every Polymarket CLOB order |
| Hyperliquid builder code | Up to 0.1% perps / 1% spot fees | Attached to every Hyperliquid order |
| Coinbase Business | x402 payment revenue (USDC per API call) | Agents pay per call to your endpoints |
| Kalshi grant | Up to $10K USDC one-time | Application |
| Polymarket grant | From $2.5M pool | Application |
| Base grant | Up to $5K + marketing support | Application |
| Brave Search API | (cost, not revenue) | Powers web search endpoint |
