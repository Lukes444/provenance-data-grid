# Show HN: Six compliance databases in one API — OFAC, FINRA, FDA, 9.89M healthcare providers

Enterprise compliance tools cost $10K-$100K/year. Government sites require manual searches with no API. I built a single API that bundles six compliance databases into fast, normalized JSON endpoints for $0.005/call.

One API call to `/compliance/screen?name=John+Smith` checks OFAC sanctions (19,596 entries), OIG excluded providers (84,224), and SAM.gov debarment in parallel. Returns CLEAR or FLAGGED in under a second.

**What's in it:**
- OFAC SDN sanctions screening (US Treasury, 19,596 entries, fuzzy matching)
- OIG LEIE exclusion list (HHS, 84,224 excluded healthcare providers/entities)
- FINRA BrokerCheck (275K+ brokers, 32K+ firms, disciplinary history)
- FDA drug + device recalls (78K+ enforcement actions with severity classification)
- 9.89M US healthcare providers (CMS NPPES)
- SEC EDGAR company details + parsed XBRL financials
- Business entity search across 5 state SOS databases
- SAM.gov federal contractor lookup

All data is loaded into local PostgreSQL databases — not proxied through government APIs. So it works when government sites are down (which is often), and responses are fast.

**Who it's for:**
- Developers building compliance into fintech, healthcare, or HR apps
- AI agents that need inline compliance checks
- Small firms that can't justify enterprise compliance tool pricing

**How it works:**
- 100 free calls/day per endpoint, no signup needed
- API key credit packs from $5 (1,000 calls)
- MCP server: `pip install pdg-mcp` — works with Claude, Cursor, Windsurf
- Compound endpoints like `/workflow/vendor-check` run OFAC + LEIE + state SOS + SAM.gov in one call and return a risk tier

Try it: `curl https://pdg.neprovenance.com/sanctions/screen?name=test`

API docs: https://pdg.neprovenance.com/docs

Built solo on dedicated US hardware. Happy to answer questions about sourcing, architecture, or the compliance data market.
