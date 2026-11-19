"""SEC EDGAR company detail lookup. Free, no key, 10 req/sec.

Provides company identity, filing history, and key financial facts
from pre-parsed XBRL data. No manual XBRL parsing needed.
"""

from core.http_client import get_client

SEC_HEADERS = {"User-Agent": "Fleet fleet@neprovenance.com", "Accept": "application/json"}


async def get_company_detail(cik: str) -> dict | None:
    """Get full company details from SEC EDGAR submissions endpoint.

    Returns company identity, tickers, SIC code, fiscal year, and recent filings.
    """
    client = await get_client()
    cik_padded = cik.zfill(10)

    resp = await client.get(
        f"https://data.sec.gov/submissions/CIK{cik_padded}.json",
        headers=SEC_HEADERS,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    data = resp.json()

    # Recent filings
    recent = data.get("filings", {}).get("recent", {})
    filing_forms = recent.get("form", [])
    filing_dates = recent.get("filingDate", [])
    filing_accessions = recent.get("accessionNumber", [])

    filings = []
    for form, date, accession in zip(filing_forms[:20], filing_dates[:20], filing_accessions[:20]):
        filings.append({
            "form": form,
            "date": date,
            "accession": accession,
        })

    return {
        "cik": cik_padded,
        "name": data.get("name"),
        "entity_type": data.get("entityType"),
        "sic": data.get("sic"),
        "sic_description": data.get("sicDescription"),
        "tickers": data.get("tickers", []),
        "exchanges": data.get("exchanges", []),
        "state_of_incorporation": data.get("stateOfIncorporation"),
        "fiscal_year_end": data.get("fiscalYearEnd"),
        "former_names": [
            {"name": fn.get("name"), "from": fn.get("from"), "to": fn.get("to")}
            for fn in data.get("formerNames", [])
        ],
        "addresses": {
            "business": _format_address(data.get("addresses", {}).get("business", {})),
            "mailing": _format_address(data.get("addresses", {}).get("mailing", {})),
        },
        "recent_filings": filings,
        "total_filings": len(filing_forms),
    }


def _format_address(addr: dict) -> dict | None:
    if not addr:
        return None
    return {
        "street": f"{addr.get('street1', '')} {addr.get('street2', '')}".strip(),
        "city": addr.get("city"),
        "state": addr.get("stateOrCountry"),
        "zip": addr.get("zipCode"),
    }


async def get_company_financials(cik: str) -> dict | None:
    """Get key financial facts from SEC EDGAR XBRL companyfacts endpoint.

    Returns pre-parsed financial data: revenue, net income, total assets, etc.
    No XBRL parsing needed — SEC provides this pre-extracted.
    """
    client = await get_client()
    cik_padded = cik.zfill(10)

    resp = await client.get(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json",
        headers=SEC_HEADERS,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    data = resp.json()
    facts = data.get("facts", {})
    us_gaap = facts.get("us-gaap", {})

    # Extract key financials (most recent annual value)
    def _latest_annual(concept: str, unit: str = "USD") -> dict | None:
        concept_data = us_gaap.get(concept, {})
        units = concept_data.get("units", {}).get(unit, [])
        # Filter for annual (10-K) filings
        annual = [u for u in units if u.get("form") == "10-K"]
        if not annual:
            return None
        latest = max(annual, key=lambda x: x.get("end", ""))
        return {
            "value": latest.get("val"),
            "period_end": latest.get("end"),
            "filed": latest.get("filed"),
        }

    return {
        "cik": cik_padded,
        "entity_name": data.get("entityName"),
        "financials": {
            "revenue": _latest_annual("Revenues") or _latest_annual("RevenueFromContractWithCustomerExcludingAssessedTax"),
            "net_income": _latest_annual("NetIncomeLoss"),
            "total_assets": _latest_annual("Assets"),
            "total_liabilities": _latest_annual("Liabilities"),
            "stockholders_equity": _latest_annual("StockholdersEquity"),
            "cash": _latest_annual("CashAndCashEquivalentsAtCarryingValue"),
            "total_debt": _latest_annual("LongTermDebt") or _latest_annual("LongTermDebtNoncurrent"),
            "shares_outstanding": _latest_annual("CommonStockSharesOutstanding", "shares"),
            "eps": _latest_annual("EarningsPerShareBasic", "USD/shares"),
        },
    }
