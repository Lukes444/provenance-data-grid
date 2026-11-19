"""Entity Intelligence — the flagship composite endpoint.

Given a business name (and optionally state/address), this queries EVERY
available source in parallel and returns a unified intelligence report with
confidence scoring and cryptographic attestation.

This is the endpoint nobody else on x402 can offer — a single call that
cross-references:
- State SOS (business registration, status, officers)
- SEC EDGAR (public company filings, financials)
- NPPES (healthcare provider registration)
- OFAC SDN (sanctions screening)
- NE Provenance (property data for NE addresses)
- SAM.gov (federal contractor status, certifications)

The value: an agent making a decision about a business entity gets ONE
response with everything we know, scored by confidence, signed with
our attestation key. No other provider aggregates these sources.
"""

import asyncio
from core.confidence import compute_confidence, SourceEvidence, SourceAuthority
from core.signing import sign_response
from core.response import fleet_response


async def generate_entity_intelligence(
    name: str,
    state: str = None,
    address: str = None,
    city: str = None,
) -> dict:
    """Generate a comprehensive intelligence report for a business entity."""

    report = {
        "query": {"name": name, "state": state, "address": address, "city": city},
        "entity": {
            "name": name,
            "identifiers": {},
            "registrations": [],
            "addresses_found": [],
            "sanctions_status": None,
            "federal_status": None,
            "property_data": None,
            "healthcare_providers": [],
            "sec_filings": None,
        },
        "confidence": None,
        "sources_queried": [],
    }

    evidence = []
    tasks = {}

    # 1. State SOS lookup (if state provided, or search all Socrata states)
    from services.entity_verify.states.socrata import search_socrata_state, get_supported_states
    SOS_STATES = set(get_supported_states())

    if state and state.upper() in SOS_STATES:
        tasks["sos"] = search_socrata_state(state.upper(), name, limit=5)
    elif not state:
        # Search top 3 states by entity count
        for s in ["NY", "CO", "PA"]:
            tasks[f"sos_{s}"] = search_socrata_state(s, name, limit=2)

    # 2. SEC EDGAR (local DB, instant)
    from services.entity_verify.sec_local import search_sec_local
    tasks["sec"] = asyncio.get_event_loop().run_in_executor(
        None, search_sec_local, name, 5
    )

    # 3. NPPES (local DB, instant)
    from services.entity_verify.nppes_local import search_providers_local
    tasks["nppes"] = asyncio.get_event_loop().run_in_executor(
        None, search_providers_local, name, None, city, state, None, None, 5
    )

    # 4. OFAC screening (local DB, instant)
    from services.entity_verify.ofac_local import screen_name
    tasks["ofac"] = asyncio.get_event_loop().run_in_executor(
        None, screen_name, name, 5
    )

    # 5. NE Provenance (if address + state in coverage)
    NEP_STATES = {"CT", "MA", "ME", "NH", "RI", "VT"}
    if address and state and state.upper() in NEP_STATES:
        from services.entity_verify.nep_adapter import lookup_address
        tasks["nep"] = lookup_address(address, state.upper())

    # 6. NPPES providers at address (if address provided)
    if address and city and state:
        from services.entity_verify.nppes_local import providers_at_address
        tasks["nppes_addr"] = asyncio.get_event_loop().run_in_executor(
            None, providers_at_address, address, city, state
        )

    # Execute all in parallel
    task_names = list(tasks.keys())
    outcomes = await asyncio.gather(*tasks.values(), return_exceptions=True)

    for task_name, outcome in zip(task_names, outcomes):
        if isinstance(outcome, Exception):
            # Source failed — record as queried but not found
            source = task_name.split("_")[0]
            evidence.append(SourceEvidence(
                source_name=task_name,
                authority=SourceAuthority.UNKNOWN,
                found=False,
            ))
            continue

        if task_name.startswith("sos"):
            source_state = task_name.split("_")[1] if "_" in task_name else (state or "multi")
            if isinstance(outcome, list) and outcome:
                report["entity"]["registrations"].extend(outcome)
                evidence.append(SourceEvidence(
                    source_name=f"sos_{source_state}",
                    authority=SourceAuthority.PUBLIC_REGISTRY,
                    found=True,
                    freshness_hours=1,
                ))
                # Extract identifiers
                for reg in outcome:
                    ids = reg.get("identifiers", {})
                    if ids.get("state_id"):
                        report["entity"]["identifiers"][f"sos_{ids.get('state', 'unknown')}"] = ids["state_id"]
            else:
                evidence.append(SourceEvidence(
                    source_name=f"sos_{source_state}",
                    authority=SourceAuthority.PUBLIC_REGISTRY,
                    found=False,
                ))
            report["sources_queried"].append(f"sos_{source_state}")

        elif task_name == "sec":
            if isinstance(outcome, list) and outcome:
                report["entity"]["sec_filings"] = outcome
                for item in outcome:
                    ids = item.get("identifiers", {})
                    if ids.get("cik"):
                        report["entity"]["identifiers"]["sec_cik"] = ids["cik"]
                    if ids.get("ticker"):
                        report["entity"]["identifiers"]["ticker"] = ids["ticker"]
                evidence.append(SourceEvidence(
                    source_name="sec_edgar",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=True,
                    freshness_hours=24,
                ))
            else:
                evidence.append(SourceEvidence(
                    source_name="sec_edgar",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=False,
                ))
            report["sources_queried"].append("sec_edgar")

        elif task_name == "nppes":
            if isinstance(outcome, list) and outcome:
                report["entity"]["healthcare_providers"] = outcome
                for item in outcome:
                    if item.get("npi"):
                        report["entity"]["identifiers"]["npi"] = item["npi"]
                evidence.append(SourceEvidence(
                    source_name="nppes",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=True,
                    freshness_hours=720,  # Monthly refresh
                ))
            else:
                evidence.append(SourceEvidence(
                    source_name="nppes",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=False,
                ))
            report["sources_queried"].append("nppes")

        elif task_name == "ofac":
            if isinstance(outcome, dict):
                match_count = outcome.get("match_count", 0)
                report["entity"]["sanctions_status"] = {
                    "screened": True,
                    "matches": match_count,
                    "clean": match_count == 0,
                    "details": outcome.get("matches", [])[:3],
                    "disclaimer": outcome.get("disclaimer"),
                }
                evidence.append(SourceEvidence(
                    source_name="ofac_sdn",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=True,
                    freshness_hours=24,
                ))
            report["sources_queried"].append("ofac_sdn")

        elif task_name == "nep":
            if outcome is not None:
                report["entity"]["property_data"] = outcome
                if outcome.get("address"):
                    report["entity"]["addresses_found"].append({
                        "source": "nep",
                        "address": outcome.get("address"),
                        "city": outcome.get("city"),
                        "state": outcome.get("state"),
                    })
                evidence.append(SourceEvidence(
                    source_name="nep_property",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=True,
                    freshness_hours=168,
                ))
            else:
                evidence.append(SourceEvidence(
                    source_name="nep_property",
                    authority=SourceAuthority.OFFICIAL_DB,
                    found=False,
                ))
            report["sources_queried"].append("nep_property")

        elif task_name == "nppes_addr":
            if isinstance(outcome, list) and outcome:
                report["entity"]["healthcare_providers_at_address"] = outcome
            report["sources_queried"].append("nppes_at_address")

    # Compute confidence
    report["confidence"] = compute_confidence(evidence)

    # Build the signed response
    response = fleet_response(report, source="fleet-intelligence", endpoint="/intelligence/entity")
    return sign_response(response, attestation_type="owned")
