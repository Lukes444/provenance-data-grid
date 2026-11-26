# r/LangChain post

**Title:** Six compliance databases as LangChain tools — OFAC, FINRA, FDA, 9.89M healthcare providers (free tier)

**Body:**

Enterprise compliance tools cost $10K+/year. Government sites have no API. I built `pdg-langchain` — LangChain tools that give your agents access to six compliance databases for $0.005/call.

```bash
pip install pdg-langchain
```

```python
from pdg_langchain import PDGSanctionsScreen, PDGEntitySearch
from langchain_openai import ChatOpenAI
from langchain.agents import initialize_agent, AgentType

tools = [PDGSanctionsScreen(), PDGEntitySearch()]
agent = initialize_agent(tools, ChatOpenAI(), agent=AgentType.OPENAI_FUNCTIONS)
agent.run("Screen 'Acme Corp' against OFAC sanctions and check their SEC filings")
```

**What's available:**
- `/compliance/screen` — OFAC + OIG LEIE + SAM.gov debarment in one call (103K+ entries)
- `/broker/search` — FINRA BrokerCheck, 275K+ brokers with disciplinary history
- `/recall/search` — FDA drug + device recalls (78K+ records)
- `/provider/search` — 9.89M US healthcare providers
- `/entity/search` — business entity search (SEC + 5 state SOS databases)
- `/company/{cik}/financials` — SEC XBRL financials

**100 free calls/day per tool, no API key needed.** Credit packs from $5 for 1,000 calls.

The use case: agents that need to do compliance checks inline — vendor onboarding, KYC, due diligence, healthcare provider verification. This is the only compliance data available as LangChain tools or MCP.

Docs: https://pdg.neprovenance.com/docs

---

# r/LocalLLaMA post

**Title:** Only MCP server with compliance data — OFAC sanctions, FINRA brokers, FDA recalls, 9.89M healthcare providers

**Body:**

If your local agent needs to do a compliance check — screen someone against sanctions lists, look up a broker's disciplinary history, search healthcare providers — there's no MCP tool for that. I built one.

```bash
pip install pdg-mcp
```

Add to Claude Desktop config:
```json
{
  "mcpServers": {
    "pdg": {
      "command": "pdg-mcp"
    }
  }
}
```

Then ask: "Screen Acme Corp for compliance issues" — it checks OFAC sanctions (19,596), OIG exclusions (84,224), and SAM.gov debarment in one call.

Also includes FINRA BrokerCheck (275K+ brokers), FDA recalls (78K+), 9.89M healthcare providers, SEC filings, and business entity search.

100 free calls/day per tool, no API key or account. This data normally costs $10K+/year from enterprise vendors or requires manual searches on government websites.

https://pdg.neprovenance.com
