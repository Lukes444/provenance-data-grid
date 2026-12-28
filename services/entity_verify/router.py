"""Entity verification service: US business lookups, federal data. (Property data disabled Dec 21, 2026.)"""

from fastapi import Depends, APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from core.config import get_cache_ttl
from core.cache import cached_get, cached_set
from core.response import fleet_response
from services.entity_verify.upstream import (
    search_sec_edgar,
    lookup_nppes,
    lookup_sam_entity,
)
from services.entity_verify.nep_adapter import lookup_address
from services.entity_verify.states.socrata import search_socrata_state, get_supported_states
from services.entity_verify.nppes_local import search_providers_local, providers_at_address
from services.entity_verify.sec_company import get_company_detail, get_company_financials
from services.entity_verify.sec_local import search_sec_local
from services.entity_verify.ofac_local import screen_name as ofac_screen

router = APIRouter(tags=["entity_verify"])


def screening_subject(
    subject: str = Query(..., description="organization or person. A person needs a paid API key, a purpose and "
                                          "certify_not_fcra=true; this API is not for employment, credit, insurance, "
                                          "housing or licensing (see /terms)."),
    purpose: str | None = Query(None, description="Required when subject=person: sanctions_export_compliance or research"),
    certify_not_fcra: bool = Query(False, description="Required true when subject=person"),
):
    """Declared on every endpoint that can return information about a named person (enforced in the middleware)."""
    return subject

# States with Socrata SOS APIs + NE Provenance states for address lookups
SOS_STATES = set(get_supported_states())  # NY, PA, CT, CO, OR
NEP_STATES = {"CT", "MA", "ME", "NH", "RI", "VT"}


@router.get("/entity/search", summary="Business entity search — SEC, NPPES (9.89M), and 5 state SOS databases")
async def entity_search(
    name: str = Query(..., description="Business name to search"),
    state: str = Query(None, description="Two-letter state code (optional)"),
):
    """Search for business entities across multiple sources.

    Sources: State SOS databases (NY, PA, CT, CO, OR), SEC EDGAR, NPPES.
    """
    ttl = get_cache_ttl("entity_verify", "search")
    state_upper = (state or "").upper() if state else None
    cache_key = f"{name.lower()}:{state_upper or 'all'}"

    cached = cached_get("entity_verify", "search", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="multi", cached=True, endpoint="/entity/search")

    results = []

    # State SOS lookups (Socrata states)
    if state_upper and state_upper in SOS_STATES:
        try:
            sos_results = await search_socrata_state(state_upper, name)
            results.extend(sos_results)
        except Exception:
            pass
    elif not state_upper:
        # Search all Socrata states if no state specified
        import asyncio
        tasks = [search_socrata_state(s, name, limit=3) for s in SOS_STATES]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, list):
                results.extend(outcome)

    # SEC EDGAR (public companies — local DB, instant)
    try:
        import asyncio
        sec_results = await asyncio.get_event_loop().run_in_executor(
            None, search_sec_local, name, 5
        )
        results.extend(sec_results)
    except Exception:
        pass

    # NPPES (healthcare providers) — use local DB (9.89M records, instant)
    try:
        import asyncio
        nppes_results = await asyncio.get_event_loop().run_in_executor(
            None, search_providers_local, name, None, None, state_upper, None, None, 5
        )
        results.extend(nppes_results)
    except Exception:
        pass

    data = {
        "query": name,
        "state": state_upper,
        "sources": ["sos_state", "sec_edgar", "nppes"],
        "sos_states_available": sorted(SOS_STATES),
        "result_count": len(results),
        "results": results,
    }

    cached_set("entity_verify", "search", ttl, cache_key, data)
    return fleet_response(data, source="multi", endpoint="/entity/search")


@router.get("/entity/federal", include_in_schema=False)
async def entity_federal(
    name: str = Query(..., description="Business name"),
):
    """DISABLED: SAM.gov is not connected yet (lookup_sam_entity is a stub). Hidden from docs."""
    raise HTTPException(status_code=503, detail="SAM.gov lookup is not available yet.")
    ttl = get_cache_ttl("entity_verify", "federal")
    cache_key = name.lower()

    cached = cached_get("entity_verify", "federal", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="sam.gov", cached=True, endpoint="/entity/federal")

    try:
        data = await lookup_sam_entity(name)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"SAM.gov lookup error: {e}")

    cached_set("entity_verify", "federal", ttl, cache_key, data)
    return fleet_response(data, source="sam.gov", endpoint="/entity/federal")


@router.get("/address/lookup", include_in_schema=False)
async def address_lookup(
    address: str = Query(..., description="Street address"),
    state: str = Query(..., description="Two-letter state code (CT, MA, ME, NH, RI, VT)"),
):
    """DISABLED: Property data last updated July 2026. Will re-enable when data is refreshed.
    Hidden from OpenAPI docs but still callable for testing."""
    state = state.upper()
    supported = {"CT", "MA", "ME", "NH", "RI", "VT"}
    if state not in supported:
        raise HTTPException(
            status_code=400,
            detail=f"State '{state}' not yet supported. Available: {', '.join(sorted(supported))}",
        )

    ttl = get_cache_ttl("entity_verify", "address_lookup")
    cache_key = f"{address.lower()}:{state}"

    cached = cached_get("entity_verify", "address_lookup", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="nep", cached=True, endpoint="/address/lookup")

    try:
        data = await lookup_address(address, state)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Address lookup error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail=f"No property found at '{address}' in {state}")

    cached_set("entity_verify", "address_lookup", ttl, cache_key, data)
    return fleet_response(data, source="nep", endpoint="/address/lookup")


@router.get("/address/enrich", summary="Address enrichment — healthcare providers + business filings at address")
async def address_enrich(
    address: str = Query(..., description="Street address"),
    city: str = Query(..., description="City name"),
    state: str = Query(..., description="Two-letter state code"),
    zip: str = Query("", description="ZIP code (optional)"),
):
    """Address enrichment: healthcare providers + business filings at an address.

    Queries all available sources in parallel and returns a combined result.
    Business filings available for NY, PA, CT, CO, OR.
    Healthcare providers available for all 50 states.
    SEC EDGAR available for public companies nationwide.
    """
    from services.entity_verify.enrichment import enrich_address

    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"enrich:{address.lower()}:{city.lower()}:{state.upper()}"

    cached = cached_get("entity_verify", "enrich", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="multi", cached=True, endpoint="/address/enrich")

    try:
        data = await enrich_address(address, city, state, zip)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Enrichment error: {e}")

    cached_set("entity_verify", "enrich", ttl, cache_key, data)
    return fleet_response(data, source="multi", endpoint="/address/enrich")


@router.get("/provider/search", summary="Healthcare provider search — 9.89M US providers by name, NPI, or specialty")
async def provider_search(
    name: str = Query(None, description="Provider or organization name"),
    npi: str = Query(None, description="NPI number (exact lookup)"),
    city: str = Query(None, description="City"),
    state: str = Query(None, description="Two-letter state code"),
    zip: str = Query(None, description="ZIP code"),
    taxonomy: str = Query(None, description="Taxonomy code (specialty)"),
    limit: int = Query(10, ge=1, le=50),
):
    """Search 9.89M US healthcare providers. Instant local lookup.

    Search by name, NPI, location, or specialty. All 50 states + territories.
    Data source: CMS NPPES (November 2026).
    """
    if not any([name, npi, city, state, zip, taxonomy]):
        raise HTTPException(status_code=400, detail="At least one search parameter required")

    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"prov:{name}:{npi}:{city}:{state}:{zip}:{taxonomy}:{limit}"

    cached = cached_get("entity_verify", "provider", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="nppes_local", cached=True, endpoint="/provider/search")

    import asyncio
    try:
        results = await asyncio.get_event_loop().run_in_executor(
            None, search_providers_local, name, npi, city, state, zip, taxonomy, limit
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Provider search error: {e}")

    data = {
        "query": {"name": name, "npi": npi, "city": city, "state": state, "zip": zip, "taxonomy": taxonomy},
        "result_count": len(results),
        "results": results,
    }

    cached_set("entity_verify", "provider", ttl, cache_key, data)
    return fleet_response(data, source="nppes_local", endpoint="/provider/search")


@router.get("/provider/at-address", summary="Providers at address — all healthcare providers registered at a location")
async def providers_at_location(
    address: str = Query(..., description="Street address"),
    city: str = Query(..., description="City"),
    state: str = Query(..., description="Two-letter state code"),
):
    """Find all healthcare providers registered at a specific address.

    Useful for verifying if an address is a real medical facility, or for
    detecting multiple suppliers at one location (Medicare compliance signal).
    """
    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"prov_addr:{address.lower()}:{city.lower()}:{state.upper()}"

    cached = cached_get("entity_verify", "provider_addr", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="nppes_local", cached=True, endpoint="/provider/at-address")

    import asyncio
    try:
        results = await asyncio.get_event_loop().run_in_executor(
            None, providers_at_address, address, city, state
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Provider lookup error: {e}")

    data = {
        "address": f"{address}, {city}, {state}",
        "provider_count": len(results),
        "providers": results,
    }

    cached_set("entity_verify", "provider_addr", ttl, cache_key, data)
    return fleet_response(data, source="nppes_local", endpoint="/provider/at-address")


@router.get("/company/{cik}", summary="SEC company details — name, tickers, SIC code, recent filings by CIK")
async def company_detail(cik: str):
    """Get SEC-registered company details: name, SIC code, tickers, addresses, recent filings.

    Use CIK number (e.g., 320193 for Apple). Get CIK from /entity/search results.
    """
    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"sec:{cik}"

    cached = cached_get("entity_verify", "company", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="sec_edgar", cached=True, endpoint="/company")

    try:
        data = await get_company_detail(cik)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"SEC EDGAR error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail=f"Company not found for CIK: {cik}")

    cached_set("entity_verify", "company", ttl, cache_key, data)
    return fleet_response(data, source="sec_edgar", endpoint="/company")


@router.get("/company/{cik}/financials", summary="SEC financials — revenue, net income, assets, EPS from XBRL filings")
async def company_financials(cik: str):
    """Get key financial data for a public company from SEC XBRL filings.

    Returns latest annual revenue, net income, total assets, liabilities,
    equity, cash, debt, shares outstanding, and EPS. Pre-parsed by SEC.
    """
    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"sec_fin:{cik}"

    cached = cached_get("entity_verify", "company_fin", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="sec_edgar", cached=True, endpoint="/company/financials")

    try:
        data = await get_company_financials(cik)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"SEC EDGAR error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail=f"Financial data not found for CIK: {cik}")

    cached_set("entity_verify", "company_fin", ttl, cache_key, data)
    return fleet_response(data, source="sec_edgar", endpoint="/company/financials")


@router.get("/sanctions/screen", summary="Sanctions and export screening — OFAC, BIS and State lists, aliases included")
async def sanctions_screen(
    _subject: str = Depends(screening_subject),
    name: str = Query(..., description="Name to screen against OFAC SDN list"),
):
    """Screen a name against the US OFAC Specially Designated Nationals (SDN) list.

    Returns scored potential matches. The lists are checked for updates every 6 hours; list_as_of gives each list's date.
    Use for sanctions checks before payments and for vendor onboarding. Not for FCRA purposes (employment, credit, insurance, housing, licensing; see /terms).

    A match indicates potential similarity only — always verify with OFAC.
    """
    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"ofac:{name.lower()}"

    cached = cached_get("entity_verify", "sanctions", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="ofac_local", cached=True, endpoint="/sanctions/screen")

    import asyncio
    try:
        data = await asyncio.get_event_loop().run_in_executor(None, ofac_screen, name)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid input: {e}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Sanctions screening error: {e}")

    cached_set("entity_verify", "sanctions", ttl, cache_key, data)
    return fleet_response(data, source="ofac_local", endpoint="/sanctions/screen")


@router.get("/broker/search", tags=["entity_verify"], summary="FINRA BrokerCheck — search broker-dealer and investment adviser firms")
async def broker_search(
    _subject: str = Depends(screening_subject),
    name: str = Query(..., description="Broker or advisor name"),
    type: str = Query("firm", description="firm (individual brokers are not offered: use brokercheck.finra.org)"),
    limit: int = Query(10, description="Max results (default 10)"),
):
    """Search FINRA BrokerCheck for registered broker-dealer and investment adviser firms (live).

    Returns CRD numbers, disclosure counts and registration status for firms.
    Individual brokers are not offered here (PDG does not screen individuals
    outside its FCRA employment service); look them up at brokercheck.finra.org.
    """
    from services.entity_verify.finra import search_brokers, search_firms

    ttl = get_cache_ttl("entity_verify", "search")
    type = "firm"  # firms only (see docstring)
    cache_key = f"finra:{type}:{name.lower()}"

    cached = cached_get("entity_verify", "broker", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="finra_brokercheck", cached=True, endpoint="/broker/search")

    try:
        if type == "firm":
            data = await search_firms(name, limit=limit)
        else:
            data = await search_brokers(name, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"FINRA BrokerCheck error: {e}")

    if isinstance(data, dict):
        data["source_attribution"] = (
            "Source: FINRA BrokerCheck (https://brokercheck.finra.org). Use is subject to FINRA's "
            "BrokerCheck terms: https://www.finra.org/investors/learn-to-invest/choosing-investment-professional/about-brokercheck/permitted-uses")
    cached_set("entity_verify", "broker", ttl, cache_key, data)
    return fleet_response(data, source="finra_brokercheck", endpoint="/broker/search")


@router.get("/recall/search", tags=["entity_verify"], summary="FDA recalls — search drug and device enforcement actions")
async def recall_search(
    query: str = Query(..., description="Company name or product keyword"),
    type: str = Query("drug", description="Recall type: drug or device"),
    limit: int = Query(10, description="Max results (default 10)"),
):
    """Search FDA enforcement actions: drug recalls, device recalls, market withdrawals.

    Returns recalling firm, product, reason, classification (I/II/III severity),
    and status (live openFDA search).
    """
    from services.entity_verify.fda import search_drug_recalls, search_device_recalls

    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"fda:{type}:{query.lower()}"

    cached = cached_get("entity_verify", "recall", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="fda_openfda", cached=True, endpoint="/recall/search")

    try:
        if type == "device":
            data = await search_device_recalls(query, limit=limit)
        else:
            data = await search_drug_recalls(query, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"FDA recall search error: {e}")

    cached_set("entity_verify", "recall", ttl, cache_key, data)
    return fleet_response(data, source="fda_openfda", endpoint="/recall/search")


@router.get("/compliance/screen", tags=["entity_verify"], summary="Compound screening — sanctions and export lists, OIG LEIE, SAM.gov and state exclusion lists in one call")
async def compliance_screen(
    _subject: str = Depends(screening_subject),
    name: str = Query(..., description="Name to screen (person or entity)"),
):
    """Run OFAC SDN and OIG LEIE exclusion list checks in parallel.
    Also checks SAM.gov exclusions and the state Medicaid and CMS lists PDG holds (see /methodology).

    Returns a unified compliance report with per-source results and overall risk status.
    - CLEAR: no matches across all databases
    - FLAGGED: potential match found (requires manual review)
    - INCOMPLETE: some checks failed

    Use this instead of calling /sanctions/screen individually when you need
    a comprehensive compliance check for vendor onboarding or business due diligence. Not for FCRA purposes (see /terms).
    """
    from services.entity_verify.compliance import run_compliance_screen

    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"compliance:{name.lower()}"

    cached = cached_get("entity_verify", "compliance", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="compliance_multi", cached=True, endpoint="/compliance/screen")

    try:
        data = await run_compliance_screen(name)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Compliance screening error: {e}")

    cached_set("entity_verify", "compliance", ttl, cache_key, data)
    return fleet_response(data, source="compliance_multi", endpoint="/compliance/screen")


@router.get("/intelligence/entity", tags=["intelligence"], summary="Entity intelligence — cross-source report with confidence score and Ed25519 attestation")
async def entity_intelligence(
    _subject: str = Depends(screening_subject),
    name: str = Query(..., description="Business or entity name"),
    state: str = Query(None, description="Two-letter state code"),
    address: str = Query(None, description="Street address (if known)"),
    city: str = Query(None, description="City (if known)"),
):
    """Comprehensive entity intelligence report. The flagship endpoint.

    Queries ALL available sources in parallel and returns a unified report:
    - State SOS business registration (NY, PA, CT, CO, OR)
    - SEC EDGAR (public company match, filings)
    - NPPES (healthcare provider match, 9.89M records)
    - OFAC SDN sanctions screening (OFAC SDN + Consolidated, BIS and State export lists, with aliases)
    - Healthcare providers at address (if address provided)

    Response includes:
    - All identifiers found (SOS IDs, CIK, NPI, ticker)
    - Registration details from every matching source
    - Sanctions screening result (clean/flagged)
    - Confidence score (0.0-1.0) based on source authority, coverage, freshness
    - Ed25519 cryptographic attestation

    This endpoint is priced higher than individual lookups because it
    delivers cross-referenced intelligence, not raw data.
    """
    from services.entity_verify.intelligence import generate_entity_intelligence

    ttl = get_cache_ttl("entity_verify", "search")
    state_upper = state.upper() if state else None
    cache_key = f"intel:{name.lower()}:{state_upper}:{(address or '').lower()}:{(city or '').lower()}"

    cached = cached_get("entity_verify", "intelligence", ttl, cache_key)
    if cached is not None:
        return cached  # Already signed

    try:
        result = await generate_entity_intelligence(
            name=name,
            state=state_upper,
            address=address,
            city=city,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Intelligence error: {e}")

    cached_set("entity_verify", "intelligence", ttl, cache_key, result)
    return result


# --- Workflow Endpoints (compound, higher-value) ---


@router.get("/workflow/vendor-check", tags=["workflow"], summary="Vendor check — sanctions, exclusion lists (LEIE, SAM.gov, state) and state business registry in one call")
async def workflow_vendor_check(
    _subject: str = Depends(screening_subject),
    name: str = Query(..., description="Vendor or entity name to screen"),
    state: str = Query(None, description="Two-letter state code for SOS lookup"),
):
    """Full vendor compliance check in one call. Runs in parallel:
    - OFAC SDN sanctions screening (OFAC SDN + Consolidated, BIS and State export lists, with aliases)
    - OIG LEIE exclusion list (OIG publishes monthly)
    - SAM.gov exclusions, state Medicaid exclusion lists and CMS revocations
    - State SOS business registration (if state provided)

    Returns a risk tier: CLEAR / REVIEW / FLAGGED with per-source results.
    Use this for vendor onboarding and business due diligence. Not for FCRA purposes (see /terms).
    """
    import asyncio

    ttl = get_cache_ttl("entity_verify", "search")
    state_upper = state.upper() if state else None
    cache_key = f"vendor:{name.lower()}:{state_upper}"

    cached = cached_get("entity_verify", "compliance", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="workflow_multi", cached=True, endpoint="/workflow/vendor-check")

    # Run compliance screen + optional SOS in parallel
    from services.entity_verify.compliance import run_compliance_screen
    compliance_task = run_compliance_screen(name)

    sos_result = None
    if state_upper:
        supported = get_supported_states()
        if state_upper in supported:
            async def _sos():
                try:
                    return await search_socrata_state(state_upper, name)
                except Exception:
                    return None
            compliance_data, sos_result = await asyncio.gather(compliance_task, _sos())
        else:
            compliance_data = await compliance_task
    else:
        compliance_data = await compliance_task

    # Build vendor check result
    risk_tier = compliance_data["overall_status"]  # CLEAR / FLAGGED / INCOMPLETE / LIMITED (person: sanctions only)

    result = {
        "query": name,
        "risk_tier": risk_tier,
        "summary": compliance_data["summary"],
        "total_matches": compliance_data["total_matches"],
        "sources_not_checked": compliance_data.get("sources_not_checked", []),
        "compliance": compliance_data["checks"],
    }

    if state_upper:
        if sos_result and sos_result.get("results"):
            entities = sos_result["results"][:5]
            result["state_registration"] = {
                "state": state_upper,
                "found": True,
                "entities": entities,
            }
        else:
            result["state_registration"] = {
                "state": state_upper,
                "found": False,
                "note": f"No business registration found in {state_upper}" if state_upper in get_supported_states() else f"{state_upper} SOS not supported (supported: {', '.join(get_supported_states())})",
            }

    result["screened_at"] = compliance_data["screened_at"]
    result["disclaimer"] = compliance_data["disclaimer"]

    cached_set("entity_verify", "compliance", ttl, cache_key, result)
    return fleet_response(result, source="workflow_multi", endpoint="/workflow/vendor-check")


@router.get("/workflow/provider-verify", tags=["workflow"], summary="Provider verification — NPI lookup plus LEIE, SAM.gov, state Medicaid and CMS checks in one call")
async def workflow_provider_verify(
    _subject: str = Depends(screening_subject),
    npi: str = Query(None, description="10-digit NPI number"),
    name: str = Query(None, description="Provider name (if NPI not known)"),
    state: str = Query(None, description="State code (helps narrow search)"),
):
    """Verify a healthcare provider and check exclusion status in one call:
    - NPI lookup from 9.89M local NPPES records
    - OIG LEIE exclusion check (OIG publishes monthly)

    Returns provider details + exclusion status (ACTIVE / EXCLUDED / NOT_FOUND).
    Use this to verify a provider's NPI record and exclusion status, for example before contracting with a provider organization. Not for FCRA purposes such as employing or credentialing an individual (see /terms).
    """
    import asyncio

    if not npi and not name:
        raise HTTPException(status_code=400, detail="Provide either 'npi' or 'name' parameter")

    ttl = get_cache_ttl("entity_verify", "search")
    cache_key = f"pv:{(npi or '').lower()}:{(name or '').lower()}:{(state or '').lower()}"

    cached = cached_get("entity_verify", "provider", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="workflow_multi", cached=True, endpoint="/workflow/provider-verify")

    loop = asyncio.get_event_loop()

    # Look up provider
    params = {}
    if npi:
        params["npi"] = npi
    if name:
        params["name"] = name
    if state:
        params["state"] = state.upper()

    providers = await loop.run_in_executor(None, lambda: search_providers_local(**params))

    if not providers:
        result = {
            "query": {"npi": npi, "name": name, "state": state},
            "status": "NOT_FOUND",
            "provider": None,
            "exclusion_check": None,
            "summary": "No matching provider found in NPPES (9.89M records).",
        }
        cached_set("entity_verify", "provider", ttl, cache_key, result)
        return fleet_response(result, source="workflow_multi", endpoint="/workflow/provider-verify")

    provider = providers[0]
    from core.screen_context import subject as _subject_now
    if _subject_now() == "organization" and provider.get("entity_type") == "individual":
        # An individual's NPI can't be checked as an organization: the organization filter would remove their
        # listings and the result would read CLEAR. Say so instead.
        return JSONResponse(status_code=400, content={
            "error": "npi_is_an_individual",
            "message": ("This NPI belongs to an individual provider. Use subject=person (a paid API key, "
                        "purpose sanctions_export_compliance or research: sanctions lists only), or, to screen a "
                        "person you employ or engage, the employment screening service: "
                        "https://pdg.neprovenance.com/employment")})
    provider_name = f"{provider.get('first_name', '')} {provider.get('last_name', '')}".strip()
    if not provider_name:
        provider_name = provider.get("organization_name", name or "")

    # LEIE exclusion check
    from services.entity_verify.compliance import _leie_check
    provider_npi = str(provider.get("npi") or npi or "") or None
    from services.entity_verify.compliance import _exclusions_db_checks
    leie, (sam, other) = await asyncio.gather(
        loop.run_in_executor(None, _leie_check, provider_name, provider_npi),
        loop.run_in_executor(None, _exclusions_db_checks, provider_name, provider_npi))

    checks = {"OIG LEIE": leie, "SAM.gov": sam, "State Medicaid and CMS lists": other}
    npi_hits = [k for k, c in checks.items() if any(m.get("match_type") == "npi" for m in c.get("matches", []))]
    name_hits = [k for k, c in checks.items() if c.get("status") == "FLAGGED" and k not in npi_hits]
    not_checked = [k for k, c in checks.items() if c.get("status") in ("ERROR", "UNAVAILABLE", "NOT_CHECKED")]
    if npi_hits:
        status, summary = "EXCLUDED", f"NPI {provider_npi} appears on: {', '.join(npi_hits)}."
    elif name_hits:
        status, summary = "REVIEW", (f"The provider's name is a potential match on: {', '.join(name_hits)}; the NPI "
                                     "is not listed there. Confirm on the official source before acting.")
    elif leie.get("status") == "NOT_CHECKED":
        status, summary = "NOT_CHECKED", ("Provider found in NPPES. Exclusion lists are not checked for an individual "
                                          "outside the employment screening service (https://pdg.neprovenance.com/employment).")
    elif leie.get("status") in ("ERROR", "UNAVAILABLE"):
        status, summary = "INCOMPLETE", "Provider found in NPPES, but the OIG LEIE check did not run."
    else:
        status, summary = "CLEAR", "Provider found in NPPES; no exclusion match by NPI or name."
    if not_checked:
        summary += f" Not checked: {', '.join(not_checked)}."
    result = {
        "query": {"npi": npi, "name": name, "state": state},
        "status": status,
        "provider": provider,
        "exclusion_check": leie,
        "sam_check": sam,
        "state_and_cms_check": other,
        "summary": f"{summary} Checked against {leie.get('entries_checked')} OIG LEIE entries"
                   + (f" (list as of {leie['list_as_of']})." if leie.get("list_as_of") else "."),
    }

    cached_set("entity_verify", "provider", ttl, cache_key, result)
    return fleet_response(result, source="workflow_multi", endpoint="/workflow/provider-verify")
