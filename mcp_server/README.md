# pdg-mcp — Provenance Data Grid MCP Server

mcp-name: io.github.Lukes444/provenance-data-grid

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

**With API key** (for more than 10 free calls/day):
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

**Screening a person or an organization.** Every screening tool takes `subject`: `organization` (companies and other organizations; individual records are left out) or `person`. Screening a person needs an API key bought with a credit pack, `purpose` (`sanctions_export_compliance` or `research`) and `certify_not_fcra: true`, and checks sanctions and export lists only. These tools are not for employment, credit, insurance, housing or licensing decisions about a person (the Fair Credit Reporting Act); see https://pdg.neprovenance.com/terms. Employment screening of applicants, employees and contractors is a separate service for verified employers: https://pdg.neprovenance.com/employment


### Compliance Workflows (compound, one-call)

| Tool | Description | Price |
|------|-------------|-------|
| `vendor_check` | Sanctions and export lists + LEIE, SAM.gov and state exclusion lists + state business registry → risk tier | $0.03 |
| `provider_verify` | NPI lookup + LEIE, SAM.gov, state Medicaid and CMS checks by NPI and name | $0.02 |
| `screen_roster` | Up to 100 organizations (or people, sanctions lists only) at once, with list dates (API key; subject, purpose and certification required; 3 credits a name) | $0.015 a name |
| `compliance_screen` | US and UK sanctions lists + LEIE, SAM.gov and state Medicaid exclusion lists in one call | $0.015 |

### Entity & Compliance (individual)

| Tool | Description | Price |
|------|-------------|-------|
| `sanctions_screen` | Sanctions screening (OFAC, BIS and State lists plus the UK Sanctions List, aliases included, checked every 6 hours) | $0.005 |
| `broker_search` | FINRA BrokerCheck, firms only | no charge |
| `recall_search` | FDA drug + device recalls (78K+ records) | $0.005 |
| `provider_search` | 9.89M US healthcare providers by name, NPI, specialty | $0.005 |
| `company_detail` | SEC company details + filings | $0.005 |
| `company_financials` | SEC XBRL financials (revenue, assets, EPS) | $0.008 |
| `entity_search` | Business entity search (SEC + 5 state SOS + NPPES) | $0.005 |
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

- **Free:** 10 calls/day per IP across all tools, no API key needed
- **API Key:** Credit packs from $5 at https://pdg.neprovenance.com/billing/plans
- **x402:** Pay per call in USDC on Base

## Links

- API Docs: https://pdg.neprovenance.com/docs
- Buy Credits: https://pdg.neprovenance.com/billing/plans
