# r/LangChain post

**Title:** Built a LangChain toolkit with 20 data tools — sanctions screening, SEC filings, healthcare providers, crypto prices (free tier included)

**Body:**

I built `pdg-langchain` — a LangChain tool package that gives your agents access to 20 data endpoints covering entity verification, compliance screening, market data, and more.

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

**What's available:**
- OFAC sanctions screening (19,596 entries, fuzzy matching)
- Business entity search (SEC + 5 state SOS databases)
- 9.89M healthcare provider lookup
- SEC company financials (pre-parsed XBRL)
- Crypto/stock prices, weather, news, web extraction

**Free tier:** 5 calls/day per tool, no API key needed. For more, credit packs start at $5 for 1,000 calls.

Docs: https://pdg.neprovenance.com/docs

Happy to hear feedback on which tools are most useful for your agents.

---

# r/LocalLLaMA post

**Title:** Free data tools for local AI agents — sanctions screening, SEC filings, 9.89M healthcare providers, crypto prices

**Body:**

Built an MCP server that gives local AI agents access to 20 data tools. Works with any MCP-compatible client (Claude Desktop, Cursor, etc.).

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

5 free calls/day per tool, no API key or account needed. Data sources are OFAC SDN, CMS NPPES, SEC EDGAR, state SOS databases, SAM.gov, CoinGecko, Brave Search, and others.

https://pdg.neprovenance.com
