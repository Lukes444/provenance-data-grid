"""FDA enforcement and recall data — drug recalls, device recalls."""

import logging
import httpx

logger = logging.getLogger("fleet.fda")

FDA_BASE = "https://api.fda.gov"


async def search_drug_recalls(query: str, limit: int = 10) -> dict:
    """Search FDA drug enforcement actions (recalls, market withdrawals)."""
    search = f'openfda.manufacturer_name:{query}'
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{FDA_BASE}/drug/enforcement.json",
            params={"search": search, "limit": limit},
        )
        if resp.status_code == 404:
            return {"query": query, "total_results": 0, "results": [], "source": "FDA openFDA"}
        resp.raise_for_status()
        data = resp.json()

    total = data.get("meta", {}).get("results", {}).get("total", 0)
    results = []

    for r in data.get("results", []):
        results.append({
            "recalling_firm": r.get("recalling_firm", ""),
            "product_description": r.get("product_description", "")[:200],
            "reason_for_recall": r.get("reason_for_recall", "")[:200],
            "classification": r.get("classification", ""),
            "status": r.get("status", ""),
            "recall_initiation_date": r.get("recall_initiation_date", ""),
            "city": r.get("city", ""),
            "state": r.get("state", ""),
            "country": r.get("country", ""),
            "voluntary_mandated": r.get("voluntary_mandated", ""),
        })

    return {
        "query": query,
        "total_results": total,
        "result_count": len(results),
        "results": results,
        "source": "FDA openFDA",
        "note": "Classification: Class I = most serious (risk of death), Class II = moderate, Class III = unlikely to cause harm.",
    }


async def search_device_recalls(query: str, limit: int = 10) -> dict:
    """Search FDA medical device recalls."""
    search = f'recalling_firm:{query}'
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{FDA_BASE}/device/recall.json",
            params={"search": search, "limit": limit},
        )
        if resp.status_code == 404:
            return {"query": query, "total_results": 0, "results": [], "source": "FDA openFDA"}
        resp.raise_for_status()
        data = resp.json()

    total = data.get("meta", {}).get("results", {}).get("total", 0)
    results = []

    for r in data.get("results", []):
        results.append({
            "recalling_firm": r.get("recalling_firm", ""),
            "product_description": (r.get("product_description", "") or "")[:200],
            "reason_for_recall": (r.get("reason_for_recall", "") or "")[:200],
            "event_date_initiated": r.get("event_date_initiated", ""),
            "recall_status": r.get("recall_status", ""),
            "product_code": r.get("product_code", ""),
            "res_event_number": r.get("res_event_number", ""),
        })

    return {
        "query": query,
        "total_results": total,
        "result_count": len(results),
        "results": results,
        "source": "FDA openFDA",
    }
