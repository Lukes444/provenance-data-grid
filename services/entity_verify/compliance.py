"""Compound compliance screening in one call: US sanctions and export lists, OIG LEIE, SAM.gov exclusions, and the state Medicaid and CMS lists in data/exclusions.db (a list that is not loaded is reported UNAVAILABLE.)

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
            **({"subject_filter": result["subject_filter"]} if result.get("subject_filter") else {}),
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
        if result.get("status") == "NOT_CHECKED":
            return {"source": "OIG LEIE", "status": "NOT_CHECKED", "match_count": 0, "matches": [],
                    "note": result.get("subject_filter")}
        return {
            **({"subject_filter": result["subject_filter"]} if result.get("subject_filter") else {}),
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


def _exclusions_db_checks(name: str, npi: str | None = None) -> tuple[dict, dict]:
    """SAM.gov exclusions, and the state Medicaid and CMS lists, from data/exclusions.db.

    Returns (sam_check, other_exclusions_check). A source that is not loaded
    is reported UNAVAILABLE, never CLEAR.
    """
    try:
        from core.exclusions_db import screen
        res = screen(name, npi=npi, limit=50)
    except Exception as e:
        logger.error(f"exclusions db check failed: {e}")
        err = {"status": "ERROR", "error": str(e), "matches": []}
        return dict(err, source="SAM.gov"), dict(err, source="State Medicaid and CMS lists")
    if res.get("status") == "NOT_CHECKED":
        nc = {"status": "NOT_CHECKED", "match_count": 0, "matches": [], "note": res.get("subject_filter")}
        return dict(nc, source="SAM.gov"), dict(nc, source="State Medicaid and CMS lists")
    srcs = res.get("sources", [])
    sam_src = [s for s in srcs if s["source"] == "sam"]
    other_src = [s for s in srcs if s["source"] != "sam"]

    def _part(label, src_list, keep):
        if not src_list:
            return {"source": label, "status": "UNAVAILABLE", "match_count": 0, "matches": [],
                    "note": f"{label} not loaded; this name was NOT checked against it."}
        ms = [m for m in res.get("matches", []) if keep(m)]
        weak = [m for m in res.get("weak_matches", []) if keep(m)]
        return {"source": label, "lists": [{"list": s["source_name"], "jurisdiction": s["jurisdiction"],
                                            "list_as_of": s["list_as_of"]} for s in src_list],
                "match_count": len(ms), "matches": ms[:10], "weak_match_count": len(weak),
                "status": "FLAGGED" if ms else "CLEAR"}

    sam_names = {s["source_name"] for s in sam_src}
    sam = _part("SAM.gov", sam_src, lambda m: m["list"] in sam_names)
    other = _part("State Medicaid and CMS lists", other_src, lambda m: m["list"] not in sam_names)
    return sam, other


async def run_compliance_screen(name: str) -> dict:
    """Run all compliance checks in parallel and return unified report."""
    loop = asyncio.get_event_loop()

    # Run OFAC and LEIE in executor (they're sync DB calls)
    # SAM.gov is trickier since it's async — run it in executor too with its own loop
    ofac_task = loop.run_in_executor(None, _ofac_check, name)
    leie_task = loop.run_in_executor(None, _leie_check, name)
    excl_task = loop.run_in_executor(None, _exclusions_db_checks, name)

    ofac, leie, (sam, other) = await asyncio.gather(ofac_task, leie_task, excl_task)

    # Overall risk assessment
    checks = [ofac, leie, sam, other]
    flagged_sources = [c["source"] for c in checks if c.get("status") == "FLAGGED"]
    error_sources = [c["source"] for c in checks if c.get("status") == "ERROR"]
    unavailable_sources = [c["source"] for c in checks if c.get("status") in ("UNAVAILABLE", "NOT_CHECKED")]

    if flagged_sources:
        overall = "FLAGGED"
        summary = f"Potential matches found in: {', '.join(flagged_sources)}. Manual review required."
    elif error_sources:
        overall = "INCOMPLETE"
        summary = f"Some checks failed: {', '.join(error_sources)}. Clear on completed checks."
        if unavailable_sources:
            summary += f" Not checked: {', '.join(unavailable_sources)}."
    elif any(c.get("status") == "NOT_CHECKED" for c in checks):
        checked = [c["source"] for c in checks if c.get("status") not in ("ERROR", "UNAVAILABLE", "NOT_CHECKED")]
        overall = "LIMITED"
        summary = (f"No matches in: {', '.join(checked)}. Not checked for an individual outside the employment "
                   f"screening service: {', '.join(unavailable_sources)}.")
    else:
        available_checks = [c for c in checks if c.get("status") not in ("ERROR", "UNAVAILABLE", "NOT_CHECKED")]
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
        **({"subject_filter": next(c.get("subject_filter") or c.get("note") for c in checks
                                   if c.get("subject_filter") or (c.get("status") == "NOT_CHECKED" and c.get("note")))}
           if any(c.get("subject_filter") or (c.get("status") == "NOT_CHECKED" and c.get("note")) for c in checks) else {}),
        "checks": {
            "ofac": ofac,
            "leie": leie,
            "sam_debarment": sam,
            "state_and_cms_exclusions": other,
        },
        "screened_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "This screening checks publicly available databases only. A CLEAR result does not guarantee compliance. A FLAGGED result indicates potential similarity requiring manual review — it is not a confirmed match. Always consult qualified compliance professionals.",
    }
