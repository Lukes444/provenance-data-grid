"""FINRA BrokerCheck API — search brokers and firms, check disciplinary history."""

import logging
import httpx

logger = logging.getLogger("fleet.finra")

FINRA_BASE = "https://api.brokercheck.finra.org"


async def search_brokers(name: str, limit: int = 10) -> dict:
    """Search FINRA BrokerCheck for individual brokers/advisors."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{FINRA_BASE}/search/individual",
            params={"query": name, "nrows": limit, "start": 0},
        )
        resp.raise_for_status()
        data = resp.json()

    hits = data.get("hits", {})
    total = hits.get("total", 0)
    results = []

    for hit in hits.get("hits", []):
        s = hit.get("_source", {})
        employments = s.get("ind_current_employments", [])
        results.append({
            "crd_number": s.get("ind_source_id", ""),
            "first_name": s.get("ind_firstname", ""),
            "middle_name": s.get("ind_middlename", ""),
            "last_name": s.get("ind_lastname", ""),
            "other_names": s.get("ind_other_names", []),
            "current_firm": employments[0] if employments else None,
            "disclosures": s.get("ind_num_of_disclosures", 0),
            "has_disclosure": s.get("ind_bc_disclosure_fl", "N") == "Y",
            "registrations_count": s.get("ind_approved_finra_registration_count", 0),
            "employments_count": s.get("ind_employments_count", 0),
            "industry_days": s.get("ind_industry_days", 0),
            "bc_scope": s.get("ind_bc_scope", ""),
            "ia_scope": s.get("ind_ia_scope", ""),
        })

    return {
        "query": name,
        "total_results": total,
        "result_count": len(results),
        "results": results,
        "source": "FINRA BrokerCheck",
        "note": "Disclosures include regulatory actions, customer complaints, and criminal matters. See brokercheck.finra.org for full details.",
    }


async def search_firms(name: str, limit: int = 10) -> dict:
    """Search FINRA BrokerCheck for broker-dealer and investment advisor firms."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{FINRA_BASE}/search/firm",
            params={"query": name, "nrows": limit, "start": 0},
        )
        resp.raise_for_status()
        data = resp.json()

    hits = data.get("hits", {})
    total = hits.get("total", 0)
    results = []

    for hit in hits.get("hits", []):
        s = hit.get("_source", {})
        results.append({
            "crd_number": s.get("firm_source_id", ""),
            "name": s.get("firm_name", ""),
            "other_names": s.get("firm_other_names", []),
            "sec_number": s.get("firm_ia_sec_number", ""),
            "disclosures": s.get("firm_num_of_disclosures", 0),
            "has_disclosure": s.get("firm_ia_disclosure_fl", "N") == "Y",
            "branches_count": s.get("firm_branches_count", 0),
            "ia_scope": s.get("firm_ia_scope", ""),
        })

    return {
        "query": name,
        "total_results": total,
        "result_count": len(results),
        "results": results,
        "source": "FINRA BrokerCheck",
    }
