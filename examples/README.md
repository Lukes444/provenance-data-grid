# PDG Examples

## due_diligence.py — Company Due Diligence Report

A standalone demo agent that chains four Provenance Data Grid endpoints to build a company due diligence report. Demonstrates how an AI agent can use PDG for compliance and research workflows.

### What it does

1. **Entity Search** (`/entity/search`) — Finds the company across SEC EDGAR, NPPES (9.89M healthcare providers), and five state Secretary of State databases.
2. **OFAC Sanctions Screening** (`/sanctions/screen`) — Checks the company name against the OFAC SDN and Consolidated sanctions lists, aliases included.
3. **SEC Financials** (`/company/{cik}/financials`) — If the entity search found a SEC CIK, pulls financial data (revenue, net income, assets, etc.) from XBRL filings.
4. **SAM.gov Federal Check** (`/entity/federal`) — Checks whether the company is registered as a federal contractor, including set-aside certifications.

### Requirements

- Python 3.10+
- `httpx` (`pip install httpx`)

### How to run

```bash
# Search for Apple (default)
python examples/due_diligence.py

# Search for a specific company
python examples/due_diligence.py "Pfizer"
python examples/due_diligence.py "Lockheed Martin"
python examples/due_diligence.py "Acme Corp"
```

### Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `PDG_BASE_URL` | No | Override the API base URL (default: `https://pdg.neprovenance.com`) |
| `PDG_API_KEY` | No | API key for authenticated/paid access. Without it, endpoints run in dry-run mode. |

### Expected output

```
Provenance Data Grid — Due Diligence Demo
Target: Apple
Base URL: https://pdg.neprovenance.com
API Key: not set (using free tier / dry-run mode)

[1/4] Searching for entity: Apple
      GET /entity/search?name=Apple
      Found 12 result(s) across SEC, NPPES, and state SOS databases
      SEC CIK found: 320193

[2/4] Screening against OFAC sanctions list
      GET /sanctions/screen?name=Apple&subject=organization
      CLEAR — no sanctions matches found

[3/4] Fetching SEC financial data
      GET /company/320193/financials
      Retrieved financial data for CIK 320193

[4/4] Checking SAM.gov federal registration
      GET /entity/federal?name=Apple
      No SAM.gov registration found


============================================================
  DUE DILIGENCE REPORT
  Subject: Apple
  Generated: 2026-11-22 14:30 UTC
  Source: Provenance Data Grid (pdg.neprovenance.com)
============================================================

  ENTITY SEARCH
  ------------------------------------------------------------
  1. [sec_edgar] APPLE INC | CIK: 320193 | Ticker: AAPL
  2. [sos_state] APPLE HOSPITALITY REIT INC | State: NY
  ...

  OFAC SANCTIONS SCREENING
  ------------------------------------------------------------
  Status: CLEAR
  No matches found on the OFAC SDN and Consolidated lists.

  SEC FINANCIAL DATA
  ------------------------------------------------------------
  Company Name: APPLE INC
  Revenue: $394,328,000,000
  Net Income: $96,995,000,000
  ...

  FEDERAL CONTRACTOR STATUS (SAM.gov)
  ------------------------------------------------------------
  Not found in SAM.gov — entity may not be a federal contractor.

============================================================
  Report complete. Data sourced from public records via PDG.
  For more: https://pdg.neprovenance.com
============================================================
```

Actual values will vary based on the company searched and current database contents.

### API access

PDG endpoints use x402 micropayments ($0.001-$0.03 per call; compliance screening from $0.005; every price is on https://pdg.neprovenance.com/endpoints). In dry-run mode (no API key), endpoints return data with pricing info in the response headers.

For paid access, visit: https://pdg.neprovenance.com
