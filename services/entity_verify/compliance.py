"""Compound compliance screening: OFAC + LEIE in one call. (SAM.gov debarment check returns UNAVAILABLE until SAM.gov is connected.)

Runs all three checks in parallel and returns a unified compliance report
with an overall risk assessment.
"""

import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger("fleet.compliance")


def _ofac_check(name: str) -> dict:
    """Screen against the OFAC SDN and Consolidated (non-SDN) lists, aliases included."""
    try:
        from services.entity_verify.ofac_local import screen_name
        result = screen_name(name, limit=5)
        return {
            "source": "US sanctions and export lists (OFAC, BIS, State)",
            "entries_checked": result.get("entries_screened"),
            "list_as_of": result.get("list_as_of"),
            "match_count": result.get("match_count", 0),
            "matches": result.get("matches", []),
            "status": "FLAGGED" if result.get("match_count", 0) > 0 else "CLEAR",
        }
    except Exception as e:
        logger.error(f"OFAC check failed: {e}")
        return {"source": "US sanctions and export lists (OFAC, BIS, State)", "status": "ERROR", "error": str(e), "matches": []}


def _leie_check(name: str, npi: str | None = None) -> dict:
    """Screen against OIG LEIE exclusion list (name, and NPI when known)."""
    try:
        from services.entity_verify.leie_local import screen_name
        result = screen_name(name, limit=5, npi=npi)
        return {
            "source": "OIG LEIE",
            "entries_checked": result.get("total_leie_entries", 0),
            "list_as_of": result.get("list_as_of"),
            "match_count": result.get("match_count", 0),
            "matches": result.get("matches", []),
            "status": "FLAGGED" if result.get("match_count", 0) > 0 else "CLEAR",
        }
    except ImportError:
        return {"source": "OIG LEIE", "status": "UNAVAILABLE", "note": "LEIE data not yet loaded", "matches": []}
    except Exception as e:
        logger.error(f"LEIE check failed: {e}")
        return {"source": "OIG LEIE", "status": "ERROR", "error": str(e), "matches": []}


def _sam_debarment_check(name: str) -> dict:
    """Check SAM.gov for debarment/exclusion status."""
    try:
        from services.entity_verify.upstream import lookup_sam_entity
        # This is async but we'll call it from the executor
        import asyncio
        loop = asyncio.new_event_loop()
        result = loop.run_until_complete(lookup_sam_entity(name))
        loop.close()

        if result.get("available") is False:
            return {
                "source": "SAM.gov",
                "match_count": 0,
                "matches": [],
                "status": "UNAVAILABLE",
                "note": "SAM.gov is not connected yet. This name was NOT checked against SAM.gov exclusions.",
            }

        if not result or not result.get("results"):
            return {
                "source": "SAM.gov",
                "match_count": 0,
                "matches": [],
                "status": "CLEAR",
                "note": "No federal exclusion records found",
            }

        matches = []
        flagged = False
        for entity in result.get("results", [])[:5]:
            status = entity.get("status", "").upper()
            if "EXCLU" in status or "DEBAR" in status or "INELIG" in status:
                flagged = True
            matches.append({
                "name": entity.get("legal_name", entity.get("name", "")),
                "status": status,
                "uei": entity.get("uei", ""),
            })

        return {
            "source": "SAM.gov",
            "match_count": len(matches),
            "matches": matches,
            "status": "FLAGGED" if flagged else "CLEAR",
        }
    except Exception as e:
        logger.error(f"SAM debarment check failed: {e}")
        return {"source": "SAM.gov", "status": "ERROR", "error": str(e), "matches": []}


async def run_compliance_screen(name: str) -> dict:
    """Run all compliance checks in parallel and return unified report."""
    loop = asyncio.get_event_loop()

    # Run OFAC and LEIE in executor (they're sync DB calls)
    # SAM.gov is trickier since it's async — run it in executor too with its own loop
    ofac_task = loop.run_in_executor(None, _ofac_check, name)
    leie_task = loop.run_in_executor(None, _leie_check, name)
    sam_task = loop.run_in_executor(None, _sam_debarment_check, name)

    ofac, leie, sam = await asyncio.gather(ofac_task, leie_task, sam_task)

    # Overall risk assessment
    checks = [ofac, leie, sam]
    flagged_sources = [c["source"] for c in checks if c.get("status") == "FLAGGED"]
    error_sources = [c["source"] for c in checks if c.get("status") == "ERROR"]
    unavailable_sources = [c["source"] for c in checks if c.get("status") == "UNAVAILABLE"]

    if flagged_sources:
        overall = "FLAGGED"
        summary = f"Potential matches found in: {', '.join(flagged_sources)}. Manual review required."
    elif error_sources:
        overall = "INCOMPLETE"
        summary = f"Some checks failed: {', '.join(error_sources)}. Clear on completed checks."
        if unavailable_sources:
            summary += f" Not checked: {', '.join(unavailable_sources)}."
    else:
        available_checks = [c for c in checks if c.get("status") not in ("ERROR", "UNAVAILABLE")]
        overall = "CLEAR"
        summary = (f"No matches found in {len(available_checks)} screening database(s): "
                   f"{', '.join(c['source'] for c in available_checks)}.")
        if unavailable_sources:
            summary += f" Not checked: {', '.join(unavailable_sources)}."

    total_matches = sum(c.get("match_count", 0) for c in checks)

    return {
        "query": name,
        "overall_status": overall,
        "summary": summary,
        "total_matches": total_matches,
        "sources_not_checked": unavailable_sources,
        "checks": {
            "ofac": ofac,
            "leie": leie,
            "sam_debarment": sam,
        },
        "screened_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "This screening checks publicly available databases only. A CLEAR result does not guarantee compliance. A FLAGGED result indicates potential similarity requiring manual review — it is not a confirmed match. Always consult qualified compliance professionals.",
    }
