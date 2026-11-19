"""Cross-source enrichment: combine property data + nearby providers + business filings.

This is the "one-stop shop" endpoint. Given an address, return everything we know
from all sources in a single call. No other x402 service aggregates this.
"""

import asyncio

# NE Provenance states for property data
NEP_STATES = {"CT", "MA", "ME", "NH", "RI", "VT"}

# States with Socrata SOS APIs
SOS_STATES = {"NY", "PA", "CT", "CO", "OR"}


async def enrich_address(address: str, city: str, state: str, zip_code: str = "") -> dict:
    """Full enrichment for a US address. Queries multiple sources in parallel."""

    state_upper = state.upper()
    result = {
        "query": {
            "address": address,
            "city": city,
            "state": state_upper,
            "zip": zip_code,
        },
        "property": None,
        "healthcare_providers_at_address": [],
        "businesses": [],
        "sources_queried": [],
    }

    tasks = {}

    # Property data (NE Provenance) if in coverage area
    if state_upper in NEP_STATES:
        from services.entity_verify.nep_adapter import lookup_address
        tasks["property"] = lookup_address(address, state_upper)
        result["sources_queried"].append("nep_property")

    # NPPES providers AT this address (local DB, instant)
    from services.entity_verify.nppes_local import providers_at_address
    tasks["nppes"] = asyncio.get_event_loop().run_in_executor(
        None, providers_at_address, address, city, state_upper
    )
    result["sources_queried"].append("nppes_local")

    # State SOS business lookup (if state has API)
    if state_upper in SOS_STATES:
        from services.entity_verify.states.socrata import search_socrata_state
        tasks["sos"] = search_socrata_state(state_upper, city, limit=5)
        result["sources_queried"].append(f"sos_{state.lower()}")

    # SEC EDGAR (search by entity name from city — lightweight)
    from services.entity_verify.upstream import search_sec_edgar
    tasks["sec"] = search_sec_edgar(city)
    result["sources_queried"].append("sec_edgar")

    # Execute all in parallel
    task_names = list(tasks.keys())
    outcomes = await asyncio.gather(*tasks.values(), return_exceptions=True)

    for name, outcome in zip(task_names, outcomes):
        if isinstance(outcome, Exception):
            continue

        if name == "property" and outcome is not None:
            result["property"] = outcome
        elif name == "nppes" and isinstance(outcome, list):
            result["healthcare_providers_at_address"] = outcome
        elif name == "sos" and isinstance(outcome, list):
            result["businesses"] = outcome
        elif name == "sec" and isinstance(outcome, list):
            result["businesses"].extend(outcome)

    return result
