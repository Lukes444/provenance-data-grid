# r/LangChain post

**Title:** Built a LangChain toolkit for compliance data — OFAC sanctions screening, 9.89M healthcare providers, SEC filings (free tier included)

**Body:**

I built `pdg-langchain` — a LangChain tool package that gives your agents direct access to compliance and entity intelligence data: OFAC sanctions screening, 9.89M US healthcare providers, SEC company filings, and business entity search across multiple states.

```bash
pip install pdg-langchain
```

```python
from pdg_langchain import PDGSanctionsScreen, PDGEntitySearch, PDGCryptoPrice
from langchain_openai import ChatOpenAI
from langchain.agents import initialize_agent, AgentType

tools = [PDGSanctionsScreen(), PDGEntitySearch(), PDGCryptoPrice()]
agent = initialize_agent(tools, ChatOpenAI(), agent=AgentType.OPENAI_FUNCTIONS)
agent.run("Screen 'Acme Corp' against OFAC sanctions and look up their SEC filings")
```

**Compliance & entity tools (the focus):**
- OFAC sanctions screening (19,596 SDN entries, exact + fuzzy matching)
- 9.89M US healthcare provider lookup (CMS NPPES)
- SEC company details + pre-parsed XBRL financials
- Business entity search (SEC + 5 state SOS databases)

**Also available:** crypto/stock prices, weather, news, web extraction

**Free tier:** 5 calls/day per tool, no API key needed. For more, credit packs start at $5 for 1,000 calls.

Docs: https://pdg.neprovenance.com/docs

Happy to hear feedback on which tools are most useful for your agents.

---

# r/LocalLLaMA post

**Title:** Free compliance tools for local AI agents — OFAC sanctions screening, 9.89M healthcare providers, SEC filings

**Body:**

Built an MCP server that gives local AI agents access to compliance and entity intelligence data — OFAC sanctions screening, 9.89M healthcare providers, SEC filings, and business entity search. Works with any MCP-compatible client (Claude Desktop, Cursor, etc.).

```bash
pip install pdg-mcp
```

Add to your MCP config:
```json
{
  "mcpServers": {
    "pdg": {
      "command": "pdg-mcp"
    }
  }
}
```

Then your agent can do things like "screen this company against OFAC sanctions" or "look up Apple's SEC financials" or "find healthcare providers in Boston."

5 free calls/day per tool, no API key or account needed. Compliance data from OFAC SDN, CMS NPPES, SEC EDGAR, state SOS databases, and SAM.gov. Also includes crypto prices, weather, news, and web extraction.

https://pdg.neprovenance.com
