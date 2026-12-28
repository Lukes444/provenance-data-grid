"""Employment screening service (FCRA consumer reports) for healthcare employers.

New England Provenance LLC acts as a consumer reporting agency for this service
only. Everything else PDG offers is not a consumer report (see /terms). The
design follows docs/research/2026-12-27-fcra-analysis.md:

- 1681e(a): users identify themselves and certify their purpose; we verify the
  employer (paid key, organization NPI in NPPES, name and state agree) before
  furnishing any report. Others wait for a manual decision (scripts/fcra_admin.py).
- 1681b(b)(1): the employer certifies the disclosure/authorization, adverse-action
  and EEO points at sign-up and again on every order.
- 1681e(d), 1681b(b)(1)(B): the Notice to Users and the Summary of Rights (CFPB
  model forms as published in the Federal Register) are given at sign-up and
  linked on every report.
- 1681e(b): identity-confirmed matching only (services/employment/matching.py).
- 1681k: public-record information from lists replaced whole with the latest
  official version (strict procedures); every record shows its list date.
- 1681g, 1681i: each report is logged (encrypted) for disclosure and disputes;
  consumers reach us through /consumer.
- Not offered to employers in Maine (CRA registration not held) or California
  (ICRAA), or for positions there.
"""

import asyncio
import io
import logging
import os
import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from core import fcra_store
from core.config import credits_for_price, get_pricing

router = APIRouter(tags=["employment"])
logger = logging.getLogger("fleet.employment")

CRA_NAME = "New England Provenance LLC (Provenance Data Grid)"
CRA_ADDRESS = "428 Lafayette Rd., Suite 101, Hampton, NH 03842"
CRA_EMAIL = "support@neprovenance.com"
BASE = "https://pdg.neprovenance.com"
BLOCKED_STATES = {"ME": "Maine", "CA": "California"}
MAX_PEOPLE = 100
NOTICE_TO_USERS = f"{BASE}/static/fcra/notice-to-users.pdf"
SUMMARY_OF_RIGHTS = f"{BASE}/static/fcra/summary-of-rights.pdf"

ACCOUNT_CERTIFICATIONS = {
    "employment_purpose_only": (
        "We will request reports only for employment purposes (evaluating a person for employment, promotion, "
        "reassignment or retention as an employee, or engagement as a contractor) and will use them for no other "
        "purpose."),
    "disclosure_and_authorization": (
        "Before requesting a report on any person, we will have given that person a clear and conspicuous written "
        "disclosure, in a document that consists solely of the disclosure, that a consumer report may be obtained "
        "for employment purposes, and obtained the person's written authorization (15 U.S.C. 1681b(b)(2))."),
    "adverse_action": (
        "Before taking any adverse action based in whole or in part on a report, we will give the person a copy of "
        "the report and 'A Summary of Your Rights Under the Fair Credit Reporting Act', and after acting we will "
        "give the notice required by 15 U.S.C. 1681m (15 U.S.C. 1681b(b)(3))."),
    "equal_employment_opportunity": (
        "Information from these reports will not be used in violation of any applicable federal or state equal "
        "employment opportunity law or regulation."),
    "notices_received": (
        "We have received and read 'Notice to Users of Consumer Reports: Obligations of Users Under the FCRA' and "
        "'A Summary of Your Rights Under the Fair Credit Reporting Act'."),
    "confidential_no_resale": (
        "We will keep reports confidential, use them only within our organization for the certified purpose, and "
        "not resell, share or pass them to anyone else, except to the person a report is about."),
    "not_maine_or_california": (
        "Our organization is not located in Maine or California, and we will not use this service for positions "
        "located in Maine or California."),
}
ORDER_CERTIFICATION = (
    "For every person in this order: we request the report only for an employment purpose; we gave the person "
    "the required stand-alone written disclosure and hold their written authorization; before any adverse action "
    "we will give them a copy of the report and the Summary of Rights, and after it the notice 15 U.S.C. 1681m "
    "requires; we will not use the report in violation of equal employment opportunity law; we will keep it "
    "confidential and not resell it; and the position is not located in Maine or California.")
RECERTIFY_DAYS = 365


def _cra_phone() -> str:
    return os.environ.get("CRA_PHONE", "")


def _key(request: Request) -> str:
    from core.x402_middleware import _extract_api_key
    return _extract_api_key(request)


def _err(status: int, code: str, msg: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": msg, **extra})


# ---------------------------------------------------------------- accounts

class AccountRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=200)
    org_npi: str = Field(..., description="The organization's own (type 2) NPI")
    address: str = Field(..., min_length=3, max_length=200)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=2)
    zip: str = Field(..., min_length=5, max_length=10)
    contact_name: str = Field(..., min_length=2, max_length=120)
    contact_email: str = Field(..., min_length=5, max_length=200)
    phone: str = Field(..., min_length=7, max_length=30)
    certifications: dict[str, bool] = Field(..., description="Every key in ACCOUNT_CERTIFICATIONS, set to true")


def _verify_employer(a: AccountRequest) -> tuple[str, dict]:
    """Return (status, verification). 'active' only when every check passes; otherwise 'pending' for Mike."""
    from services.entity_verify.nppes_local import search_providers_local
    from core.name_match import score
    from core.exclusions_db import screen as exclusions
    checks, problems = {}, []
    npi = re.sub(r"\D", "", a.org_npi)
    rows = search_providers_local(npi=npi, limit=1) if len(npi) == 10 else []
    org = rows[0] if rows else None
    checks["nppes_found"] = bool(org)
    if not org:
        problems.append("organization NPI not found among active NPPES records")
    else:
        checks["nppes_name"] = org["name"]
        checks["nppes_state"] = org["address"]["state"]
        checks["is_organization"] = org["entity_type"] == "organization"
        checks["name_score"] = round(score(a.business_name, org["name"]), 3)
        if not checks["is_organization"]:
            problems.append("NPI belongs to an individual, not an organization")
        if checks["name_score"] < 0.8:
            problems.append("business name does not match the NPPES organization name")
        if (org["address"]["state"] or "").upper() != a.state.upper():
            problems.append("state does not match the NPPES practice state")
    ex = exclusions(a.business_name, npi=npi or None, limit=5)
    checks["employer_on_exclusion_list"] = bool(ex.get("matches"))
    if ex.get("matches"):
        problems.append("the organization's name or NPI matches an exclusion list")
    ok, missing = fcra_store.configured()
    if not ok:
        problems.append("service not yet open (missing: " + ", ".join(missing) + ")")
    checks["problems"] = problems
    checks["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # 1681e(a) needs a reasonable effort to verify who the employer is. NPPES data is public, so these checks are
    # evidence for Mike's review, not the verification itself: every account waits for a call-back to the phone
    # number NPPES lists for the organization (or an email to its own domain) and a state business-registry check
    # (ops/FCRA-RUNBOOK.md).
    return "pending", checks


@router.post("/employment/account", summary="Apply for an employment-screening account (FCRA)")
async def create_account(a: AccountRequest, request: Request):
    from core.api_keys import is_paid_key, key_hash
    key = _key(request)
    if not key or not is_paid_key(key):
        return _err(403, "paid_key_required",
                    "Employment screening needs an API key bought with a credit pack (not a free trial key), so we "
                    f"know who you are. Buy credits at {BASE}/billing/plans, then apply with that key.")
    st = a.state.strip().upper()
    if st in BLOCKED_STATES:
        return _err(403, "state_not_served", f"This service is not offered to employers in {BLOCKED_STATES[st]}.")
    missing = [k for k in ACCOUNT_CERTIFICATIONS if not a.certifications.get(k)]
    if missing:
        return _err(400, "certifications_required", "Every certification must be given.",
                    missing=missing, certifications=ACCOUNT_CERTIFICATIONS)
    kh = key_hash(key)
    if fcra_store.get_account(kh):
        return _err(409, "account_exists", "This key already has an account; GET /employment/account for its status.")
    status, verification = await asyncio.get_event_loop().run_in_executor(None, _verify_employer, a)
    certs = {k: {"text": ACCOUNT_CERTIFICATIONS[k], "given": True,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")} for k in ACCOUNT_CERTIFICATIONS}
    fields = a.model_dump(exclude={"certifications"})
    fields["state"] = st
    acct = fcra_store.create_account(kh, fields, status, verification, certs)
    return {"account_id": acct["id"], "status": acct["status"],
            "message": ("We received your application. Before any report is furnished we verify your organization: "
                        "we call the phone number listed for it in the NPI registry (or email its own domain) and "
                        "check its state business registration. We reply by email, normally within two business "
                        "days. ") +
                       f"Read the Notice to Users ({NOTICE_TO_USERS}) and the Summary of Rights ({SUMMARY_OF_RIGHTS}).",
            "notice_to_users": NOTICE_TO_USERS, "summary_of_rights": SUMMARY_OF_RIGHTS}


@router.get("/employment/account", summary="Status of your employment-screening account")
async def account_status(request: Request):
    from core.api_keys import key_hash
    key = _key(request)
    acct = fcra_store.get_account(key_hash(key)) if key else None
    if not acct:
        return _err(404, "no_account", f"No employment-screening account for this key. Apply at {BASE}/employment.")
    return {k: acct[k] for k in ("id", "business_name", "status", "created_at", "decided_at")}


class Recertify(BaseModel):
    certifications: dict[str, bool]


@router.post("/employment/account/recertify", summary="Renew your account certifications (required every year)")
async def recertify(req: Recertify, request: Request):
    from core.api_keys import key_hash
    key = _key(request)
    acct = fcra_store.get_account(key_hash(key)) if key else None
    if not acct:
        return _err(404, "no_account", "No employment-screening account for this key.")
    missing = [k for k in ACCOUNT_CERTIFICATIONS if not req.certifications.get(k)]
    if missing:
        return _err(400, "certifications_required", "Every certification must be given.",
                    missing=missing, certifications=ACCOUNT_CERTIFICATIONS)
    certs = {k: {"text": ACCOUNT_CERTIFICATIONS[k], "given": True,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")} for k in ACCOUNT_CERTIFICATIONS}
    fcra_store.recertify(acct["key_hash"], certs)
    return {"account_id": acct["id"], "certified": True}


# ---------------------------------------------------------------- screening

class Candidate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=80)
    middle_name: str | None = Field(None, max_length=80)
    last_name: str = Field(..., min_length=1, max_length=120)
    dob: str = Field(..., description="Date of birth, YYYY-MM-DD (required)")
    npi: str | None = Field(None, description="Individual NPI, if the person has one")
    license_number: str | None = Field(None, max_length=40)
    license_state: str | None = Field(None, max_length=2)
    ref: str | None = Field(None, max_length=60, description="Your own reference, e.g. employee number")


class OrderRequest(BaseModel):
    people: list[Candidate] = Field(..., min_length=1, max_length=MAX_PEOPLE)
    certify_order: bool = Field(False, description="Must be true: " + ORDER_CERTIFICATION)
    format: str = Field("pdf", description="pdf or json")


def _report(c: Candidate, run_id: str, acct: dict, now: str, stale: set[str]) -> tuple[dict, dict]:
    from services.employment.matching import screen_person
    name = " ".join(filter(None, [c.first_name, c.middle_name, c.last_name]))
    suppressed = fcra_store.suppressed_keys(c.first_name, c.last_name, c.dob)
    consumer = {"first_name": c.first_name, "middle_name": c.middle_name, "last_name": c.last_name,
                "name": name, "dob": c.dob, "npi": c.npi, "license_number": c.license_number,
                "license_state": c.license_state, "ref": c.ref}
    res = screen_person({"name": name, "dob": c.dob, "npi": c.npi, "license_number": c.license_number,
                         "license_state": c.license_state}, suppressed, stale)
    report = {"report_id": fcra_store.new_report_id(), "run_id": run_id, "report_date": now, "employer": acct["business_name"],
              "person": {k: consumer[k] for k in ("name", "dob", "npi", "license_number", "license_state", "ref") if consumer[k]},
              "result": res["result"], "confirmed_records": res["confirmed_records"],
              "lists_not_checked": len(stale),
              "statements_of_dispute": fcra_store.statements_for(c.first_name, c.last_name, c.dob)}
    return consumer, report


@router.post("/employment/screen", summary="Order employment screening reports (FCRA; verified employers only)")
async def order(req: OrderRequest, request: Request):
    from core.api_keys import key_hash, validate_and_debit, get_key_info
    from services.employment.matching import coverage_notes
    ok, missing = fcra_store.configured()
    if not ok:
        return _err(503, "service_not_open", "Employment screening is not open yet.")
    key = _key(request)
    acct = fcra_store.get_account(key_hash(key)) if key else None
    if not acct:
        return _err(403, "no_account", f"Apply for an employment-screening account first: {BASE}/employment")
    if acct["status"] != "active":
        return _err(403, "account_not_active", f"Your account is {acct['status']}.")
    certified = datetime.fromisoformat(acct.get("certified_at") or acct["created_at"])
    if (datetime.now(timezone.utc) - certified).days > RECERTIFY_DAYS:
        return _err(403, "recertification_required",
                    "Your certifications are more than a year old. Renew them: POST /employment/account/recertify.")
    if not req.certify_order:
        return _err(400, "certification_required", ORDER_CERTIFICATION)
    from services.employment.matching import list_freshness
    blocking, stale = await asyncio.get_event_loop().run_in_executor(None, list_freshness)
    if blocking:
        return _err(503, "lists_not_current",
                    "We can't issue reports right now because a list is not current: " + "; ".join(blocking) +
                    ". Nothing was charged. Try again later.")
    for p in req.people:
        # Exactly YYYY-MM-DD (date.fromisoformat alone also takes 19800102 and week dates, which would hash
        # differently for suppressions and skip the DOB searches). Normalized before anything uses it.
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", (p.dob or "").strip()):
                raise ValueError
            d = date.fromisoformat(p.dob.strip())
            if not (1900 <= d.year <= date.today().year - 14):
                raise ValueError
            p.dob = d.isoformat()
        except ValueError:
            return _err(400, "bad_dob", f"Give a full date of birth as YYYY-MM-DD for {p.first_name} {p.last_name}.")
    from core.api_keys import refund_credits
    per = credits_for_price(get_pricing("entity_verify", "compliance"))
    needed = per * len(req.people)
    have = (get_key_info(key) or {}).get("credits_remaining") or 0
    if have < needed:
        return _err(402, "payment_required", f"This order needs {needed} credits; the key has {have}.",
                    credits_needed=needed, buy_credits=f"{BASE}/billing/plans")

    # Build every report first; charge; log all in one transaction; refund if anything fails after the charge.
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    loop = asyncio.get_event_loop()
    try:
        pairs = await asyncio.gather(*(loop.run_in_executor(None, _report, c, run_id, acct, now, stale)
                                       for c in req.people))
        notes = coverage_notes(stale)
    except Exception:
        logger.exception("employment screening failed (run %s)", run_id)
        return _err(503, "screening_failed", "Screening failed before any report was issued. Nothing was charged. "
                                             "Try again later or write to support@neprovenance.com.")
    for _, r in pairs:
        r["coverage"] = notes
    okd, err = validate_and_debit(key, needed)
    if not okd:
        return _err(402, "payment_required", err, credits_needed=needed, buy_credits=f"{BASE}/billing/plans")
    try:
        await loop.run_in_executor(None, fcra_store.log_reports, acct["id"], run_id, pairs)
    except Exception:
        logger.exception("employment report logging failed (run %s)", run_id)
        refund_credits(key, needed)
        return _err(503, "logging_failed", "The reports could not be recorded, so none was issued. "
                                           "Your credits were returned.")
    reports = []
    for _, r in pairs:
        out_r = dict(r)
        out_r["confirmed_records"] = [{k: v for k, v in x.items() if k != "record_key"} for x in r["confirmed_records"]]
        reports.append(out_r)
    out = {"run_id": run_id, "report_date": now, "employer": acct["business_name"], "reports": reports,
           "credits_charged": needed, "consumer_reporting_agency": _cra_block(),
           "notice_to_users": NOTICE_TO_USERS, "summary_of_rights": SUMMARY_OF_RIGHTS}
    info = get_key_info(key) or {}
    headers = {"X-Credits-Charged": str(needed), "X-Credits-Remaining": str(info.get("credits_remaining", ""))}
    if req.format.lower() == "json":
        return JSONResponse(content=out, headers=headers)
    try:
        pdf = _pdf(out)
    except Exception:
        # The reports are logged and charged: deliver them as JSON rather than lose them.
        logger.exception("employment PDF failed (run %s); returning JSON", run_id)
        return JSONResponse(content=dict(out, note="The PDF could not be built; these are the same reports."),
                            headers=headers)
    headers["Content-Disposition"] = f'attachment; filename="pdg-employment-reports-{now[:10]}-{run_id[:8]}.pdf"'
    return Response(content=pdf, media_type="application/pdf", headers=headers)


def _cra_block() -> dict:
    return {"name": CRA_NAME, "address": CRA_ADDRESS, "phone": _cra_phone(), "email": CRA_EMAIL,
            "consumer_page": f"{BASE}/consumer"}


def _latin1(s) -> str:
    return str(s if s is not None else "").encode("latin-1", "replace").decode("latin-1")


def _pdf(out: dict) -> bytes:
    from fpdf import FPDF
    cra = out["consumer_reporting_agency"]
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(True, margin=15)

    def line(txt, size=9, bold=False, h=5):
        pdf.set_font("Helvetica", "B" if bold else "", size)
        pdf.multi_cell(0, h, _latin1(txt), new_x="LMARGIN", new_y="NEXT")

    for r in out["reports"]:
        pdf.add_page()
        line("Employment screening report", 15, True, 8)
        line("A consumer report under the Fair Credit Reporting Act, for employment purposes.", 9)
        pdf.ln(2)
        line(f"Consumer reporting agency: {cra['name']}, {cra['address']}. Phone {cra['phone']}. "
             f"Email {cra['email']}. Consumer requests and disputes: {cra['consumer_page']}", 8)
        line(f"Report ID {r['report_id']}  |  Report date {r['report_date']} (UTC)  |  Requested by {r['employer']}", 8)
        pdf.ln(2)
        p = r["person"]
        line("Person screened", 10, True)
        line(f"{p.get('name')}  |  Date of birth {p.get('dob')}" + (f"  |  NPI {p['npi']}" if p.get("npi") else "") +
             (f"  |  License {p['license_number']} ({p.get('license_state') or ''})" if p.get("license_number") else "") +
             (f"  |  Your ref {p['ref']}" if p.get("ref") else ""), 9)
        pdf.ln(2)
        line(f"Result: {r['result']}" + (f" ({r['lists_not_checked']} list(s) not checked; see below)"
                                          if r.get("lists_not_checked") else ""), 12, True, 7)
        if r["confirmed_records"]:
            for rec in r["confirmed_records"]:
                bits = [f"{rec['list']} (list dated {rec.get('list_as_of') or 'n/a'})",
                        f"confirmed by {rec['confirmed_by']}", rec.get("status", "")]
                if rec.get("listed_date"):
                    bits.append(f"listed {rec['listed_date']}")
                if rec.get("listed"):
                    bits.append(f"listed {rec['listed']}")
                if rec.get("reason_as_published"):
                    bits.append(f"reason as published: {rec['reason_as_published']}")
                if rec.get("program"):
                    bits.append(f"program {rec['program']}")
                if rec.get("note"):
                    bits.append(rec["note"])
                line("- " + "; ".join(b for b in bits if b), 9)
        else:
            line("No record on the lists below could be confirmed as relating to this person with the identifiers "
                 "provided.", 9)
        for st in r.get("statements_of_dispute") or []:
            pdf.ln(1)
            line("Statement of dispute from the person screened (15 U.S.C. 1681i):", 9, True)
            line(st, 8, h=4)
        pdf.ln(2)
        line("How records are confirmed on each list", 10, True)
        for n in r["coverage"]:
            line(f"- {n['list']}: {n['confirms_with']}", 7, h=4)
        pdf.ln(2)
        line("A record is reported only when the name matches and a second identifier agrees (date of birth, NPI, or "
             "license number and state) and no identifier conflicts. Each list is used in its latest official "
             "version, replaced whole, and its date is shown. An exclusion listed more than 7 years ago is reported "
             "without its date or reason unless the reason is a criminal conviction.", 7, h=4)
        pdf.ln(1)
        line("For the employer: before taking adverse action based in whole or in part on this report, give the "
             "person a copy of it and 'A Summary of Your Rights Under the Fair Credit Reporting Act' "
             f"({SUMMARY_OF_RIGHTS}). After acting, give the notice required by 15 U.S.C. 1681m, including this "
             "agency's name, address and phone number, a statement that the agency did not make the decision and "
             "cannot explain why it was made, and the person's right to a free copy of this report within 60 days and "
             f"to dispute it with the agency. Forms: {BASE}/employment/forms", 7, h=4)
        pdf.ln(1)
        line("For the person screened: you may get a free copy of the information we hold about you and dispute "
             f"anything incomplete or inaccurate: {cra['consumer_page']}, {cra['email']}, {cra['phone']}, or by mail "
             f"to {cra['address']}.", 7, h=4)
    return bytes(pdf.output())


# ---------------------------------------------------------------- pages

def _static(name: str) -> str:
    from pathlib import Path
    html = (Path(__file__).resolve().parents[2] / "static" / name).read_text()
    html = html.replace("{{CRA_PHONE}}", _cra_phone() or "(not yet published)")
    if fcra_store.configured()[0]:
        html = html.replace('<meta name="robots" content="noindex">\n', "")  # indexable once the service is open
    return html


@router.get("/employment", include_in_schema=False, response_class=HTMLResponse)
async def employment_page():
    return HTMLResponse(_static("employment.html"))


@router.get("/employment/forms", include_in_schema=False, response_class=HTMLResponse)
async def employment_forms():
    return HTMLResponse(_static("employment-forms.html"))


@router.get("/consumer", include_in_schema=False, response_class=HTMLResponse)
async def consumer_page():
    return HTMLResponse(_static("consumer.html"))
