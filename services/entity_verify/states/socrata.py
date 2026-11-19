"""Socrata SODA API adapter for state Secretary of State business entity lookups.

Covers: NY, PA, CT, CO, OR — all free, no key required.
Each state has different field names but we normalize to a common schema.
"""

from core.http_client import get_client

# State configurations: endpoint URL and field mappings
SOCRATA_STATES = {
    "NY": {
        "endpoint": "https://data.ny.gov/resource/n9v6-gdp6.json",
        "name_field": "current_entity_name",
        "search_field": "current_entity_name",
        "fields": {
            "id": "dos_id",
            "name": "current_entity_name",
            "entity_type": "entity_type",
            "status": "entity_status",  # may not exist in all records
            "formation_date": "initial_dos_filing_date",
            "jurisdiction": "jurisdiction",
            "county": "county",
            "agent_name": "registered_agent_name",
            "agent_address": ["dos_process_address_1", "dos_process_city", "dos_process_state", "dos_process_zip"],
        },
        "dedup_field": "dos_id",
    },
    "PA": {
        "endpoint": "https://data.pa.gov/resource/xvd7-5r2c.json",
        "name_field": "business_name",
        "search_field": "business_name",
        "fields": {
            "id": "filing_number",
            "name": "business_name",
            "entity_type": "typeofbusinessregistration",
            "status": None,  # not in PA dataset
            "formation_date": "creationdate",
            "county": "shortcountyname",
            "agent_name": None,
            "agent_address": ["address_line1", "city", "state", "zip"],
        },
        "dedup_field": "filing_number",
    },
    "CT": {
        "endpoint": "https://data.ct.gov/resource/n7gp-d28j.json",
        "name_field": "name",
        "search_field": "name",
        "fields": {
            "id": "accountnumber",
            "name": "name",
            "entity_type": None,
            "status": "status",
            "formation_date": "date_registration",
            "agent_name": None,
            "agent_address": ["mailing_address"],
        },
        "dedup_field": "accountnumber",
    },
    "CO": {
        "endpoint": "https://data.colorado.gov/resource/4ykn-tg5h.json",
        "name_field": "entityname",
        "search_field": "entityname",
        "fields": {
            "id": "entityid",
            "name": "entityname",
            "entity_type": "entitytype",
            "status": "entitystatus",
            "formation_date": "entityformdate",
            "jurisdiction": "jurisdictonofformation",
            "agent_name": ["agentfirstname", "agentlastname"],
            "agent_address": ["agentprincipaladdress1", "agentprincipalcity", "agentprincipalstate", "agentprincipalzipcode"],
        },
        "dedup_field": "entityid",
    },
    "OR": {
        "endpoint": "https://data.oregon.gov/resource/tckn-sxa6.json",
        "name_field": "business_name",
        "search_field": "business_name",
        "fields": {
            "id": "registry_number",
            "name": "business_name",
            "entity_type": "entity_type",
            "status": None,
            "formation_date": "registry_date",
            "agent_name": None,
            "agent_address": ["city", "state", "zip"],
        },
        "dedup_field": "registry_number",
    },
}


def _extract_field(record: dict, field_spec) -> str | None:
    """Extract a field value from a record, handling list (concatenated) fields."""
    if field_spec is None:
        return None
    if isinstance(field_spec, str):
        return record.get(field_spec)
    if isinstance(field_spec, list):
        parts = [str(record.get(f, "")).strip() for f in field_spec if record.get(f)]
        return ", ".join(parts) if parts else None
    return None


async def search_socrata_state(state: str, name: str, limit: int = 10) -> list[dict]:
    """Search for business entities in a Socrata-backed state SOS database."""
    config = SOCRATA_STATES.get(state)
    if not config:
        return []

    client = await get_client()

    # Socrata SODA query with LIKE for partial matching
    search_name = name.replace("'", "''")  # escape single quotes for SoQL
    params = {
        "$where": f"upper({config['search_field']}) like '%{search_name.upper()}%'",
        "$limit": min(limit * 3, 50),  # over-fetch for dedup
        "$order": f"{config['search_field']} ASC",
    }

    resp = await client.get(config["endpoint"], params=params)
    resp.raise_for_status()
    records = resp.json()

    # Deduplicate (PA and OR have multiple rows per entity)
    seen = set()
    results = []
    dedup_key = config["dedup_field"]

    for rec in records:
        entity_id = rec.get(dedup_key)
        if entity_id in seen:
            continue
        seen.add(entity_id)

        fields = config["fields"]
        result = {
            "name": _extract_field(rec, fields["name"]),
            "source": f"sos_{state.lower()}",
            "identifiers": {
                "state_id": str(entity_id) if entity_id else None,
                "state": state,
            },
            "type": "business_entity",
            "entity_type": _extract_field(rec, fields.get("entity_type")),
            "status": _extract_field(rec, fields.get("status")),
            "formation_date": _extract_field(rec, fields.get("formation_date")),
            "jurisdiction": _extract_field(rec, fields.get("jurisdiction")),
            "registered_agent": _extract_field(rec, fields.get("agent_name")),
            "agent_address": _extract_field(rec, fields.get("agent_address")),
        }

        results.append(result)
        if len(results) >= limit:
            break

    return results


def get_supported_states() -> list[str]:
    """Return list of states with Socrata SOS APIs."""
    return sorted(SOCRATA_STATES.keys())
