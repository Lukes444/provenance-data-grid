# Show HN: I built x402-paywalled data APIs for AI agents

I built Provenance Data Grid — 20 data endpoints that AI agents can call for entity verification, sanctions screening, SEC filings, healthcare provider lookup, crypto prices, weather, and more.

The idea: free public data is scattered across dozens of government and market APIs, each with different formats, rate limits, and reliability issues. I aggregate them into normalized, fast endpoints and sell access per-call. "Bottled water" for AI agents.

**Three ways to pay:**
- Free tier: 5 calls/day per endpoint, no signup
- API key: credit packs from $5 (card/Apple Pay)
- x402 protocol: pay per call in USDC on Base (no account needed)

**What's in it:**
- OFAC sanctions screening (19,596 SDN entries, fuzzy matching)
- 9.89M US healthcare providers (CMS NPPES)
- SEC EDGAR company details + pre-parsed XBRL financials
- Business entity search across 5 state SOS databases
- SAM.gov federal contractor lookup
- Crypto prices (single + 3-source verified with Ed25519 signatures)
- Stock quotes, weather, news, web extraction
- Prediction markets (Polymarket + Kalshi)

**For AI agent builders:**
- MCP server: `pip install pdg-mcp` — works with Claude Desktop, Cursor, etc.
- LangChain tools: `pip install pdg-langchain`
- OpenAPI spec for ChatGPT custom GPTs
- All responses include source attribution and cache metadata

API docs: https://pdg.neprovenance.com/docs
MCP config: https://pdg.neprovenance.com/llms.txt

Built solo. Running on dedicated US hardware. Happy to answer questions about the architecture, x402 payment protocol, or the "bottled water" business model.
