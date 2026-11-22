# Show HN: OFAC sanctions screening and 9.89M healthcare provider lookup as MCP tools for AI agents

I built Provenance Data Grid — compliance and entity intelligence endpoints that AI agents can call directly. Screen names against OFAC sanctions, search 9.89M US healthcare providers, look up SEC filings, and query business entities across multiple states.

The core idea: government compliance data (OFAC SDN list, CMS NPPES, SEC EDGAR, state SOS databases) is scattered across agencies with inconsistent formats, rate limits, and downtime. I load it all into my own databases and serve it as fast, normalized endpoints. "Bottled water" for agents that need compliance data.

**Compliance & entity data (the focus):**
- OFAC sanctions screening (19,596 SDN entries, exact + fuzzy matching)
- 9.89M US healthcare providers (CMS NPPES — name, NPI, specialty, address)
- SEC EDGAR company details + pre-parsed XBRL financials
- Business entity search across 5 state Secretary of State databases
- SAM.gov federal contractor lookup
- Cross-source entity intelligence with confidence scoring

**Also available:**
- Crypto prices (single + 3-source verified with Ed25519 signatures)
- Stock quotes, weather, news, web extraction, prediction markets

**Three ways to pay:**
- Free tier: 5 calls/day per endpoint, no signup
- API key: credit packs from $5 (card/Apple Pay)
- x402 protocol: pay per call in USDC on Base (no account needed)

**For AI agent builders:**
- MCP server: `pip install pdg-mcp` — works with Claude Desktop, Cursor, etc.
- LangChain tools: `pip install pdg-langchain`
- OpenAPI spec for ChatGPT custom GPTs
- All responses include source attribution and cache metadata

API docs: https://pdg.neprovenance.com/docs
MCP config: https://pdg.neprovenance.com/llms.txt

Built solo. Running on dedicated US hardware. Happy to answer questions about the architecture, compliance data sourcing, or the "bottled water" business model.
