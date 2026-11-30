# pdg-mcp — Provenance Data Grid MCP Server

mcp-name: io.github.lukes444/provenance-data-grid

Compliance and entity intelligence tools for AI agents via the Model Context Protocol. OFAC sanctions screening, OIG LEIE exclusions, FINRA BrokerCheck, FDA recalls, 9.89M healthcare provider lookup, SEC filings, business entity search, plus market data, weather, and more. 25 tools. Works with Claude Desktop, Cursor, Windsurf, and any MCP-compatible client.

## Install

```bash
pip install pdg-mcp
```

## Configure

**Claude Desktop** (`~/.claude/settings.json`):
```json
{
  "mcpServers": {
    "pdg": {
      "command": "pdg-mcp"
    }
  }
}
```

**With API key** (for more than 100 free calls/day):
```json
{
  "mcpServers": {
    "pdg": {
      "command": "pdg-mcp",
      "env": {
        "PDG_API_KEY": "pdg_your_key_here"
      }
    }
  }
}
```

## Tools

### Compliance Workflows (compound, one-call)

| Tool | Description | Price |
|------|-------------|-------|
| `vendor_check` | Full vendor compliance: OFAC + LEIE + SOS + SAM.gov → risk tier | $0.03 |
| `provider_verify` | Healthcare provider lookup + LEIE exclusion check | $0.02 |
| `compliance_screen` | OFAC + LEIE + SAM.gov debarment in one call | $0.015 |

### Entity & Compliance (individual)

| Tool | Description | Price |
|------|-------------|-------|
| `sanctions_screen` | OFAC SDN screening (19,596 entries, fuzzy matching) | $0.005 |
| `broker_search` | FINRA BrokerCheck (275K+ brokers, disciplinary history) | $0.005 |
| `recall_search` | FDA drug + device recalls (78K+ records) | $0.005 |
| `provider_search` | 9.89M US healthcare providers by name, NPI, specialty | $0.005 |
| `company_detail` | SEC company details + filings | $0.005 |
| `company_financials` | SEC XBRL financials (revenue, assets, EPS) | $0.008 |
| `entity_search` | Business entity search (SEC + 5 state SOS + NPPES) | $0.005 |
| `entity_federal` | SAM.gov federal contractor lookup | $0.008 |
| `address_enrich` | Multi-source address enrichment | $0.008 |

### Market Data, Weather & Web

| Tool | Description |
|------|-------------|
| `crypto_price` | Crypto price, 24h change, volume, market cap |
| `stock_price` | US stock quotes |
| `weather` | Global weather + 48h forecast |
| `weather_us` | NWS weather + alerts (US only) |
| `news_search` | News headlines by keyword |
| `web_extract` | URL to clean markdown |
| `web_search` | Brave Search results |
| `market_search` | Prediction markets (Polymarket + Kalshi) |
| `market_quote` | Prediction market quotes |
| `chain_balance` | Wallet balances (Base/ETH/Arbitrum) |
| `chain_gas` | Gas prices |
| `chain_tx` | Transaction details |

## Pricing

- **Free:** 100 calls/day per tool, no API key needed
- **API Key:** Credit packs from $5 at https://pdg.neprovenance.com/billing/plans
- **x402:** Pay per call in USDC on Base

## Links

- API Docs: https://pdg.neprovenance.com/docs
- Buy Credits: https://pdg.neprovenance.com/billing/plans
