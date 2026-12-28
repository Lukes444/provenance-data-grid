"""Batch screening of a roster, with a dated screening record (JSON or PDF).

POST /screen/batch screens up to 100 people or organizations against every
list PDG holds (US sanctions and export lists, UK Sanctions List, OIG LEIE,
SAM.gov and the state Medicaid and CMS lists that are loaded) and returns a
result per person plus the list dates, so the run can be filed as a record.

Nothing in the request is stored: the roster and the record exist only in
this request and its response. An API key is required; each person costs
the compound-screen price in credits.
"""

import asyncio
import io
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from core.config import get_pricing, credits_for_price
from core import freshness

router = APIRouter(tags=["screening"])

MAX_PEOPLE = 100
METHOD = (
    "Each name is compared with every listed name and alias. Legal-form words (Inc, LLC, Corp...) and word "
    "order are ignored and small misspellings are tolerated; a score of 0.86 or more is a potential match "
    "that needs review, 0.80 to 0.86 is a weak (partial-name) match shown for context. An NPI that appears "
    "on an exclusion list is always reported. A potential match is not a confirmed hit: confirm it on the "
    "official source (for OIG LEIE, by SSN or EIN) before acting."
)
NOT_A_CERTIFICATION = (
    "This record shows that a screening was run, when, against which lists and with what result. It is a "
    "screening-grade record, not a certification of compliance and not legal advice."
)


class Person(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="Full name of the person or organization")
    npi: str | None = Field(None, description="10-digit NPI, if known")
    ref: str | None = Field(None, max_length=100, description="Your own reference (for example a vendor ID)")


# Permitted purposes (see /terms). PDG is not a consumer reporting agency:
# employment (hiring, retention, contractors), credit, insurance, housing,
# licensing and other FCRA purposes are not allowed here.
PURPOSES = {
    "vendor_due_diligence": "Vendor, supplier or business-partner due diligence",
    "sanctions_export_compliance": "Sanctions and export-control compliance (not an FCRA purpose)",
    "research": "Research",
}
CERTIFICATION = (
    "The user certified that this screening is not used, in whole or in part, as a factor in a person's "
    "eligibility for employment (including hiring, retention and contractors), credit, insurance, housing, "
    "a license or any other purpose under 15 U.S.C. 1681b (see pdg.neprovenance.com/terms)."
)


class BatchRequest(BaseModel):
    people: list[Person] = Field(..., min_length=1, max_length=MAX_PEOPLE)
    format: str = Field("json", description="json or pdf")
    subject: str | None = Field(None, description="Required: organization (companies and other organizations) or "
                                                  "person (individuals; needs a paid API key and purpose "
                                                  "sanctions_export_compliance or research)")
    purpose: str | None = Field(None, description="Required: " + ", ".join(PURPOSES))
    certify_not_fcra: bool = Field(False, description=(
        "Required true: the results will not be used as a factor in employment (hiring, retention, "
        "contractors), credit, insurance, housing, licensing or any other FCRA purpose."))


def _lists_screened(subject: str | None = None) -> list[dict]:
    """The lists a run actually checked. For a list of people (outside the FCRA employment service) only the
    sanctions and export lists are checked, so only those are listed."""
    from core.exclusions_db import sources
    out = []
    o, c, u, l = (freshness.get(k) for k in ("ofac", "csl", "uk", "leie"))
    if o:
        out.append({"list": "OFAC SDN and Consolidated (non-SDN) lists, with aliases", "as_of": o.get("source_last_modified")})
    for name, as_of in sorted((c.get("source_last_updated") or {}).items()):
        out.append({"list": name, "as_of": as_of})
    if u:
        out.append({"list": "UK Sanctions List", "as_of": u.get("report_date")})
    if subject == "person":
        return out
    if l:
        out.append({"list": "HHS OIG List of Excluded Individuals/Entities (LEIE)", "as_of": l.get("source_last_modified")})
    for s in sources():
        out.append({"list": s["source_name"], "as_of": s["list_as_of"] or s["loaded_at"]})
    return out


def _screen_one(p: Person) -> dict:
    from services.entity_verify.ofac_local import screen_name as sanctions
    from services.entity_verify.leie_local import screen_name as leie
    from core.exclusions_db import screen as exclusions
    s = sanctions(p.name, limit=5)
    l = leie(p.name, limit=5, npi=p.npi)
    e = exclusions(p.name, npi=p.npi, limit=5)

    def _m(src, ms):
        return [{"list": m.get("list") or src, "name": m.get("name"), "matched_name": m.get("matched_name"),
                 "match_type": m.get("match_type"), "score": m.get("similarity"),
                 "npi": m.get("npi"), "detail": {k: m.get(k) for k in ("program", "excltype", "exclusion_type",
                                                                         "excldate", "exclusion_date", "state")
                                                  if m.get(k)}}
                for m in ms]

    matches = _m("Sanctions", s["matches"]) + _m("OIG LEIE", l["matches"]) + _m("Exclusions", e["matches"])
    npi_hit = any(m["match_type"] == "npi" for m in matches)
    return {
        "ref": p.ref, "name": p.name, "npi": p.npi,
        "status": "EXCLUDED_BY_NPI" if npi_hit else ("REVIEW" if matches else "CLEAR"),
        "potential_matches": matches,
        "weak_match_count": s.get("weak_match_count", 0) + l.get("weak_match_count", 0) + e.get("weak_match_count", 0),
    }


def _latin1(s) -> str:
    return str(s if s is not None else "").encode("latin-1", "replace").decode("latin-1")


def _pdf(record: dict) -> bytes:
    from fpdf import FPDF
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 9, "Screening record (not a consumer report)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for line in (f"Run ID: {record['run_id']}", f"Run at: {record['run_at']} (UTC)",
                 f"People screened: {len(record['results'])}",
                 f"Potential matches: {sum(1 for r in record['results'] if r['status'] != 'CLEAR')}",
                 f"Purpose (stated by the user): {record['purpose']}; list of: {'people' if record.get('subject') == 'person' else 'organizations'}",
                 "Provider: Provenance Data Grid (pdg.neprovenance.com), New England Provenance LLC"):
        pdf.cell(0, 5, _latin1(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Lists screened (date of each list)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    for l in record["lists_screened"]:
        pdf.multi_cell(0, 4, _latin1(f"- {l['list']}: {l['as_of'] or 'date not published'}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Results", new_x="LMARGIN", new_y="NEXT")
    for r in record["results"]:
        pdf.set_font("Helvetica", "B", 9)
        head = f"{r['status']}: {r['name']}" + (f"  (NPI {r['npi']})" if r.get("npi") else "") + (f"  [ref {r['ref']}]" if r.get("ref") else "")
        pdf.multi_cell(0, 5, _latin1(head), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8)
        for m in r["potential_matches"]:
            d = ", ".join(f"{k} {v}" for k, v in (m.get("detail") or {}).items())
            pdf.multi_cell(0, 4, _latin1(f"   {m['list']}: {m['name']} (score {m['score']}, {m['match_type']}){'; ' + d if d else ''}"),
                           new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 5, "Method", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(0, 4, _latin1(METHOD), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.multi_cell(0, 4, _latin1(record["subject_filter"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.multi_cell(0, 4, _latin1(record["certification"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.multi_cell(0, 4, _latin1(NOT_A_CERTIFICATION), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


@router.post("/screen/batch", summary="Screen a vendor or business list (up to 100) against every list, with a dated record (JSON or PDF); permitted purposes only")
async def screen_batch(req: BatchRequest, request: Request):
    """Screen up to 100 organizations or people, for a permitted purpose (see /terms; not for
    employment, credit, insurance, housing, licensing or any other FCRA purpose), in one call against the US sanctions and export lists,
    the UK Sanctions List, OIG LEIE, SAM.gov exclusions and the state Medicaid and CMS lists PDG holds.

    Returns one result per person (CLEAR, REVIEW or EXCLUDED_BY_NPI), the date of every list screened,
    and the method. Set format to "pdf" for a printable screening record. Nothing you send is stored.
    Requires an API key (X-API-Key); each person costs the compound screen's price in credits.
    """
    from core.x402_middleware import _extract_api_key
    from core.api_keys import validate_and_debit, get_key_info
    if req.purpose not in PURPOSES or not req.certify_not_fcra:
        return JSONResponse(status_code=400, content={
            "error": "purpose_required",
            "message": ("Set purpose to one of " + ", ".join(PURPOSES) + " and certify_not_fcra to true. "
                        "PDG is not a consumer reporting agency: screening for employment (hiring, retention, "
                        "contractors), credit, insurance, housing or licensing is not permitted. See /terms."),
            "purposes": PURPOSES})
    key = _extract_api_key(request)
    if req.subject not in ("organization", "person"):
        return JSONResponse(status_code=400, content={
            "error": "subject_required",
            "message": ("Set subject to organization (a list of companies or other organizations) or person (a list "
                        "of individuals). Employment screening of people: https://pdg.neprovenance.com/employment")})
    if req.subject == "person":
        from core.api_keys import is_paid_key
        if not key or not is_paid_key(key):
            return JSONResponse(status_code=403, content={
                "error": "paid_key_required_for_person",
                "message": ("Screening individuals needs an API key bought with a credit pack "
                            "(https://pdg.neprovenance.com/billing/plans); trial keys can screen organizations only. "
                            "For employment screening use https://pdg.neprovenance.com/employment.")})
        if req.purpose not in ("sanctions_export_compliance", "research"):
            return JSONResponse(status_code=400, content={
                "error": "purpose_not_allowed_for_person",
                "message": "For a list of people the purpose must be sanctions_export_compliance or research."})
    per_person = credits_for_price(get_pricing("entity_verify", "compliance"))
    needed = per_person * len(req.people)
    if not key:
        return JSONResponse(status_code=402, content={
            "error": "api_key_required",
            "message": (f"Batch screening needs an API key: {per_person} credits per person, {needed} for this "
                        "roster. Get a free trial key (100 credits): POST https://pdg.neprovenance.com/billing/trial/instant"),
            "buy_credits": "https://pdg.neprovenance.com/billing/plans"})
    ok, err = validate_and_debit(key, needed)
    if not ok:
        return JSONResponse(status_code=402 if "credits" in err.lower() else 403, content={
            "error": "payment_required" if "credits" in err.lower() else "invalid_key", "message": err,
            "credits_needed": needed, "buy_credits": "https://pdg.neprovenance.com/billing/plans"})

    from core.screen_context import SUBJECT, ORG_NOTE, PERSON_NOTE
    SUBJECT.set(req.subject)  # enforced inside the matchers (worker threads inherit it)
    loop = asyncio.get_event_loop()
    results = await asyncio.gather(*(loop.run_in_executor(None, _screen_one, p) for p in req.people))
    record = {
        "run_id": str(uuid.uuid4()),
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lists_screened": _lists_screened(req.subject),
        "subject": req.subject,
        "subject_filter": ORG_NOTE if req.subject == "organization" else PERSON_NOTE,
        "purpose": PURPOSES[req.purpose],
        "certification": CERTIFICATION,
        "results": results,
        "summary": {"screened": len(results),
                    "clear": sum(1 for r in results if r["status"] == "CLEAR"),
                    "review": sum(1 for r in results if r["status"] == "REVIEW"),
                    "excluded_by_npi": sum(1 for r in results if r["status"] == "EXCLUDED_BY_NPI")},
        "credits_charged": needed,
        "method": METHOD,
        "disclaimer": NOT_A_CERTIFICATION,
    }
    info = get_key_info(key) or {}
    headers = {"X-Credits-Charged": str(needed), "X-Screen-Subject": req.subject, "X-Screen-Purpose": req.purpose}
    if info.get("credits_remaining") is not None:
        headers["X-Credits-Remaining"] = str(info["credits_remaining"])
    if req.format.lower() == "pdf":
        headers["Content-Disposition"] = f'attachment; filename="pdg-screening-{record["run_at"][:10]}-{record["run_id"][:8]}.pdf"'
        return Response(content=_pdf(record), media_type="application/pdf", headers=headers)
    return JSONResponse(content=record, headers=headers)
