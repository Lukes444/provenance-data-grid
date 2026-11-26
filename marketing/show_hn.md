# Show HN: Six compliance databases in one API — OFAC, FINRA, FDA, 9.89M healthcare providers

Enterprise compliance tools cost $10K-$100K/year. Government sites require manual searches with no API. I built a single API that bundles six compliance databases and makes them accessible to any developer or AI agent for $0.005/call.

One API call to `/compliance/screen?name=John+Smith` checks OFAC sanctions (19,596 entries), OIG excluded providers (84,224), and SAM.gov debarment in parallel. Returns CLEAR or FLAGGED in under a second.

**What's in it:**
- OFAC SDN sanctions screening (US Treasury, 19,596 entries, fuzzy matching)
- OIG LEIE exclusion list (HHS, 84,224 excluded healthcare providers/entities)
- FINRA BrokerCheck (275K brokers, 32K firms, disciplinary history)
- FDA drug + device recalls (78K+ enforcement actions with severity classification)
- 9.89M US healthcare providers (CMS NPPES)
- SEC EDGAR company details + parsed XBRL financials
- Business entity search across 5 state SOS databases
- SAM.gov federal contractor lookup

**Who it's for:**
- Developers building compliance into fintech, healthcare, or HR apps
- AI agents that need inline compliance checks (only MCP server for this data)
- Small firms that can't justify enterprise compliance tool pricing

**How it works:**
- 100 free calls/day per endpoint, no signup
- API key credit packs from $5 (1,000 calls)
- MCP server: `pip install pdg-mcp` — works with Claude, Cursor, etc.
- LangChain tools: `pip install pdg-langchain`

API docs: https://pdg.neprovenance.com/docs

Built solo on dedicated US hardware. Data loaded from official government sources (Treasury, HHS, SEC, FINRA, FDA). Happy to answer questions about sourcing, architecture, or the market.
