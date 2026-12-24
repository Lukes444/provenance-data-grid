"""Upstream fetchers for entity verification. SEC EDGAR and NPPES are free, no key."""

from core.http_client import get_client


# --- SEC EDGAR (free, no key, 10 req/sec) ---

SEC_COMPANY_SEARCH = "https://efts.sec.gov/LATEST/search-index"
SEC_COMPANY_TICKERS = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"


async def search_sec_edgar(name: str, limit: int = 5) -> list[dict]:
    client = await get_client()

    # Use the full-text search endpoint
    resp = await client.get(
        "https://efts.sec.gov/LATEST/search-index",
        params={
            "q": f'"{name}"',
            "dateRange": "custom",
            "startdt": "2020-01-01",
            "forms": "10-K,10-Q,8-K",
        },
        headers={
            "User-Agent": "Fleet fleet@neprovenance.com",
            "Accept": "application/json",
        },
    )

    # Fallback: use company tickers file for simple name matching
    if resp.status_code != 200:
        return await _search_sec_tickers(name, limit)

    data = resp.json()
    results = []
    seen = set()

    for hit in data.get("hits", {}).get("hits", [])[:limit * 3]:
        source = hit.get("_source", {})
        entity_name = source.get("entity_name", "")
        cik = source.get("entity_id", "")

        if cik in seen:
            continue
        seen.add(cik)

        results.append({
            "name": entity_name,
            "source": "sec_edgar",
            "identifiers": {"cik": cik},
            "type": "public_company",
            "sic_code": source.get("sic"),
            "state": source.get("state_of_incorp"),
        })

        if len(results) >= limit:
            break

    return results


async def _search_sec_tickers(name: str, limit: int = 5) -> list[dict]:
    client = await get_client()
    resp = await client.get(
        SEC_COMPANY_TICKERS,
        headers={"User-Agent": "Fleet fleet@neprovenance.com"},
    )
    if resp.status_code != 200:
        return []

    data = resp.json()
    name_lower = name.lower()
    results = []

    for entry in data.values():
        if name_lower in entry.get("title", "").lower():
            results.append({
                "name": entry["title"],
                "source": "sec_edgar",
                "identifiers": {
                    "cik": str(entry["cik_str"]).zfill(10),
                    "ticker": entry.get("ticker"),
                },
                "type": "public_company",
            })
            if len(results) >= limit:
                break

    return results


# --- NPPES REST API (free, no key) ---

NPPES_API = "https://npiregistry.cms.hhs.gov/api/"


async def lookup_nppes(name: str, state: str = None, limit: int = 5) -> list[dict]:
    client = await get_client()

    params = {
        "version": "2.1",
        "limit": limit,
        "skip": 0,
    }

    # Try as organization first
    params["organization_name"] = f"{name}*"
    if state:
        params["state"] = state

    resp = await client.get(NPPES_API, params=params)
    resp.raise_for_status()
    data = resp.json()

    results = []
    for item in data.get("results", []):
        basic = item.get("basic", {})
        addresses = item.get("addresses", [])
        practice_addr = next(
            (a for a in addresses if a.get("address_purpose") == "LOCATION"),
            addresses[0] if addresses else {},
        )

        taxonomies = item.get("taxonomies", [])
        primary_taxonomy = next(
            (t for t in taxonomies if t.get("primary")),
            taxonomies[0] if taxonomies else {},
        )

        results.append({
            "name": basic.get("organization_name") or f"{basic.get('first_name', '')} {basic.get('last_name', '')}".strip(),
            "source": "nppes",
            "identifiers": {"npi": str(item.get("number", ""))},
            "type": "healthcare_provider",
            "entity_type": "organization" if basic.get("organization_name") else "individual",
            "address": {
                "street": practice_addr.get("address_1", ""),
                "city": practice_addr.get("city", ""),
                "state": practice_addr.get("state", ""),
                "zip": practice_addr.get("postal_code", ""),
            },
            "specialty": primary_taxonomy.get("desc", ""),
            "status": basic.get("status", ""),
        })

    return results


# --- SAM.gov (uses bulk data in DB, or REST API) ---

SAM_API = "https://api.sam.gov/entity-information/v3/entities"


async def lookup_sam_entity(name: str) -> dict:
    """Look up entity in SAM.gov. First tries local DB, falls back to API.

    Note: SAM.gov API requires a free API key (register at sam.gov).
    Until we have bulk data loaded, this returns a stub.
    """
    # TODO: Query fleet.sam_entities table once bulk data is loaded
    # TODO: Fall back to SAM.gov REST API if not found locally

    return {
        "query": name,
        "available": False,
        "note": "SAM.gov lookup is not connected yet. No SAM.gov check was performed.",
        "results": [],
    }
