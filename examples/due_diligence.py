#!/usr/bin/env python3
"""
Due Diligence Report — Provenance Data Grid (PDG) Demo Agent

This script demonstrates how an AI agent can use multiple PDG endpoints
together to build a company due diligence report. It chains four API calls
in sequence, extracting data from each to inform the next.

Endpoints used:
  1. /entity/search    — Find the company across SEC, NPPES, and state databases
  2. /sanctions/screen — Check the company against the OFAC SDN sanctions list
  3. /company/{cik}/financials — Pull SEC financial data (if public company)
  4. /entity/federal   — Check SAM.gov federal contractor registration

Usage:
  python examples/due_diligence.py "Apple"
  python examples/due_diligence.py "Pfizer"
  python examples/due_diligence.py                  # defaults to "Apple"

Environment:
  PDG_BASE_URL  — override base URL (default: https://pdg.neprovenance.com)
  PDG_API_KEY   — optional API key for authenticated access

No dependencies beyond httpx and the Python standard library.
"""

import sys
import os
import json
from datetime import datetime, timezone

try:
    import httpx
except ImportError:
    print("ERROR: httpx is required. Install it with: pip install httpx")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("PDG_BASE_URL", "https://pdg.neprovenance.com")
API_KEY = os.environ.get("PDG_API_KEY", "")

# Timeout for each request (seconds). PDG endpoints are fast, but network
# latency and upstream calls (especially SAM.gov) can vary.
TIMEOUT = 15.0


# ---------------------------------------------------------------------------
# Helper: make a GET request to a PDG endpoint
# ---------------------------------------------------------------------------

def pdg_get(client: httpx.Client, path: str, params: dict | None = None) -> dict | None:
    """Make a GET request to PDG and return the parsed JSON, or None on error.

    PDG returns a standard envelope: {"data": ..., "meta": {...}}.
    We return the full response so callers can inspect both data and meta.
    """
    headers = {}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"

    try:
        resp = client.get(
            f"{BASE_URL}{path}",
            params=params,
            headers=headers,
            timeout=TIMEOUT,
        )

        # HTTP 402 means payment required — the endpoint works but needs credits
        if resp.status_code == 402:
            print(f"  [{path}] 402 Payment Required — endpoint is paywalled.")
            print(f"           Set PDG_API_KEY or visit {BASE_URL} for access.")
            return None

        # Any other non-success status
        if resp.status_code != 200:
            print(f"  [{path}] HTTP {resp.status_code}: {resp.text[:200]}")
            return None

        return resp.json()

    except httpx.TimeoutException:
        print(f"  [{path}] Request timed out after {TIMEOUT}s")
        return None
    except Exception as e:
        print(f"  [{path}] Error: {e}")
        return None


# ---------------------------------------------------------------------------
# Step 1: Search for the company across all available databases
# ---------------------------------------------------------------------------

def step_entity_search(client: httpx.Client, company_name: str) -> dict:
    """Search for a company by name. Returns entity search results.

    This endpoint queries SEC EDGAR, NPPES (healthcare providers),
    and state Secretary of State databases (NY, PA, CT, CO, OR).
    """
    print(f"\n[1/4] Searching for entity: {company_name}")
    print(f"      GET /entity/search?name={company_name}")

    result = pdg_get(client, "/entity/search", {"name": company_name})

    if not result:
        return {"found": False, "results": [], "cik": None}

    data = result.get("data", result)
    count = data.get("result_count", 0)
    results = data.get("results", [])

    print(f"      Found {count} result(s) across SEC, NPPES, and state SOS databases")

    # Try to extract a CIK (SEC identifier) from results for use in step 3.
    # SEC results typically have a "cik" or "CIK" field.
    cik = None
    for r in results:
        if r.get("source") == "sec_edgar" and r.get("cik"):
            cik = str(r["cik"])
            print(f"      SEC CIK found: {cik}")
            break

    return {"found": count > 0, "results": results, "cik": cik}


# ---------------------------------------------------------------------------
# Step 2: Screen against OFAC sanctions list
# ---------------------------------------------------------------------------

def step_compliance_screen(client: httpx.Client, company_name: str) -> dict:
    """Run compound compliance screening: OFAC SDN + OIG LEIE + SAM.gov debarment.

    This single call checks three databases in parallel:
    - OFAC SDN + Consolidated lists (US Treasury, refreshed daily)
    - OIG LEIE excluded healthcare providers/entities (refreshed monthly) (HHS)
    - SAM.gov: federal debarment/exclusion records
    """
    print(f"\n[2/4] Running compound compliance screening")
    print(f"      GET /compliance/screen?name={company_name}&subject=organization")

    result = pdg_get(client, "/compliance/screen", {"name": company_name, "subject": "organization"})

    if not result:
        return {"screened": False, "overall_status": "ERROR", "checks": {}}

    data = result.get("data", result)
    status = data.get("overall_status", "ERROR")
    total = data.get("total_matches", 0)

    if status == "CLEAR":
        print(f"      CLEAR — no matches across {sum(1 for c in data.get('checks', {}).values() if c.get('status') != 'UNAVAILABLE')} screening databases")
    elif status == "FLAGGED":
        print(f"      FLAGGED — {total} potential match(es) found!")
    else:
        print(f"      {status}")

    return {"screened": True, **data}


# ---------------------------------------------------------------------------
# Step 3: Pull SEC financials (only if we found a CIK in step 1)
# ---------------------------------------------------------------------------

def step_financials(client: httpx.Client, cik: str | None) -> dict:
    """Fetch SEC XBRL financial data for the company.

    Only possible if step 1 found a CIK (Central Index Key) — meaning the
    company is publicly traded and files with the SEC.
    """
    print(f"\n[3/4] Fetching SEC financial data")

    if not cik:
        print("      SKIPPED — no SEC CIK found (company may be private)")
        return {"available": False}

    print(f"      GET /company/{cik}/financials")

    result = pdg_get(client, f"/company/{cik}/financials")

    if not result:
        return {"available": False}

    data = result.get("data", result)
    print(f"      Retrieved financial data for CIK {cik}")

    return {"available": True, "financials": data}


# ---------------------------------------------------------------------------
# Step 4: Check SAM.gov federal contractor registration
# ---------------------------------------------------------------------------

def step_federal_check(client: httpx.Client, company_name: str) -> dict:
    """Check if the company is registered in SAM.gov as a federal contractor.

    SAM.gov registration is required for any entity doing business with the
    US federal government. The response includes set-aside certifications
    like HUBZone, 8(a), and WOSB.
    """
    print(f"\n[4/4] Checking SAM.gov federal registration")
    print(f"      GET /entity/federal?name={company_name}")

    result = pdg_get(client, "/entity/federal", {"name": company_name})

    if not result:
        return {"registered": False}

    data = result.get("data", result)
    entities = data.get("results", data.get("entities", []))

    if entities:
        print(f"      Found {len(entities)} SAM.gov registration(s)")
        return {"registered": True, "entities": entities}
    else:
        print("      No SAM.gov registration found")
        return {"registered": False}


# ---------------------------------------------------------------------------
# Report: Format and print the due diligence report
# ---------------------------------------------------------------------------

def print_report(company_name: str, entity: dict, compliance: dict,
                 financials: dict, federal: dict) -> None:
    """Print a formatted due diligence report to stdout."""

    sep = "=" * 60
    sub = "-" * 60
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    print(f"\n\n{sep}")
    print(f"  DUE DILIGENCE REPORT")
    print(f"  Subject: {company_name}")
    print(f"  Generated: {now}")
    print(f"  Source: Provenance Data Grid (pdg.neprovenance.com)")
    print(f"{sep}")

    # --- Entity Search Results ---
    print(f"\n  ENTITY SEARCH")
    print(f"  {sub}")
    if entity["found"]:
        for i, r in enumerate(entity["results"][:10], 1):
            source = r.get("source", "unknown")
            name = r.get("name", r.get("entity_name", r.get("title", "N/A")))
            extra = ""
            if r.get("cik"):
                extra += f" | CIK: {r['cik']}"
            if r.get("ticker"):
                extra += f" | Ticker: {r['ticker']}"
            if r.get("npi"):
                extra += f" | NPI: {r['npi']}"
            if r.get("state"):
                extra += f" | State: {r['state']}"
            print(f"  {i}. [{source}] {name}{extra}")
    else:
        print("  No entities found in any database.")

    # --- Compliance Screening ---
    print(f"\n  COMPLIANCE SCREENING (OFAC + LEIE + SAM.gov)")
    print(f"  {sub}")
    if not compliance.get("screened"):
        print("  Screening could not be completed.")
    else:
        status = compliance.get("overall_status", "UNKNOWN")
        total = compliance.get("total_matches", 0)
        print(f"  Overall Status: {status}")
        print(f"  {compliance.get('summary', '')}")
        for check_name, check in compliance.get("checks", {}).items():
            src = check.get("source", check_name)
            st = check.get("status", "?")
            mc = check.get("match_count", 0)
            checked = check.get("entries_checked", "?")
            print(f"    {src}: {st} ({mc} matches across {checked} entries)")
            for m in check.get("matches", [])[:3]:
                name = m.get("name", m.get("sdn_name", "N/A"))
                sim = m.get("similarity", m.get("score", ""))
                print(f"      - {name}{f' (similarity: {sim})' if sim else ''}")

    # --- SEC Financials ---
    print(f"\n  SEC FINANCIAL DATA")
    print(f"  {sub}")
    if not financials["available"]:
        print("  Not available (company may be private or CIK not found).")
    else:
        fin = financials["financials"]
        # The financials response structure may vary; print what we find
        for key in ["company_name", "cik", "fiscal_year_end"]:
            if key in fin:
                label = key.replace("_", " ").title()
                print(f"  {label}: {fin[key]}")

        # Print financial metrics if present
        metrics = fin.get("metrics", fin)
        metric_keys = [
            ("revenue", "Revenue"),
            ("net_income", "Net Income"),
            ("total_assets", "Total Assets"),
            ("total_liabilities", "Total Liabilities"),
            ("stockholders_equity", "Stockholders' Equity"),
            ("cash_and_equivalents", "Cash & Equivalents"),
            ("total_debt", "Total Debt"),
            ("shares_outstanding", "Shares Outstanding"),
            ("eps", "Earnings Per Share"),
        ]
        printed_any = False
        for key, label in metric_keys:
            val = metrics.get(key)
            if val is not None:
                # Format large numbers with commas
                if isinstance(val, (int, float)) and abs(val) >= 1000:
                    print(f"  {label}: ${val:,.0f}")
                elif isinstance(val, (int, float)):
                    print(f"  {label}: {val}")
                else:
                    print(f"  {label}: {val}")
                printed_any = True
        if not printed_any:
            # Dump whatever we got
            for k, v in metrics.items():
                if k not in ("company_name", "cik", "fiscal_year_end"):
                    print(f"  {k}: {v}")

    # --- SAM.gov Federal Registration ---
    print(f"\n  FEDERAL CONTRACTOR STATUS (SAM.gov)")
    print(f"  {sub}")
    if not federal["registered"]:
        print("  Not found in SAM.gov — entity may not be a federal contractor.")
    else:
        for ent in federal["entities"][:5]:
            ent_name = ent.get("legal_business_name", ent.get("name", "N/A"))
            uei = ent.get("uei", ent.get("unique_entity_id", "N/A"))
            status = ent.get("registration_status", ent.get("status", "N/A"))
            print(f"  Name: {ent_name}")
            print(f"  UEI: {uei}")
            print(f"  Status: {status}")
            # Print certifications if present
            certs = ent.get("certifications", ent.get("set_asides", []))
            if certs:
                print(f"  Certifications: {', '.join(str(c) for c in certs)}")
            print()

    # --- Footer ---
    print(f"\n{sep}")
    print(f"  Report complete. Data sourced from public records via PDG.")
    print(f"  For more: https://pdg.neprovenance.com")
    print(f"{sep}\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    # Get company name from command line or use default
    if len(sys.argv) > 1:
        company_name = " ".join(sys.argv[1:])
    else:
        company_name = "Apple"
        print(f"No company name provided. Using default: {company_name}")
        print(f"Usage: python {sys.argv[0]} \"Company Name\"")

    print(f"\nProvenance Data Grid — Due Diligence Demo")
    print(f"Target: {company_name}")
    print(f"Base URL: {BASE_URL}")
    if API_KEY:
        print(f"API Key: configured")
    else:
        print(f"API Key: not set (using free tier / dry-run mode)")

    # Use a single httpx client for connection reuse across all calls
    with httpx.Client() as client:

        # Step 1: Find the company
        entity = step_entity_search(client, company_name)

        # Step 2: Compound compliance screening (OFAC + LEIE + SAM debarment)
        compliance = step_compliance_screen(client, company_name)

        # Step 3: SEC financials (depends on CIK from step 1)
        financials = step_financials(client, entity["cik"])

        # Step 4: Federal contractor check
        federal = step_federal_check(client, company_name)

    # Print the formatted report
    print_report(company_name, entity, compliance, financials, federal)


if __name__ == "__main__":
    main()
