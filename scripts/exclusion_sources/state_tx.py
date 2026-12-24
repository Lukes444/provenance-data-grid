"""Texas HHSC OIG: Medicaid exclusions (the portal's "TEXT version" download).

The download is an ASP.NET postback on the official page (no login): GET the
page, then POST its hidden form fields with the download button as the event
target. The file holds everyone ever excluded; rows with a reinstatement date
on or before today are left out (a future reinstatement date is kept and shown).
"""

import csv
import html
import io
import re
from datetime import date

import httpx

from exclusion_sources._common import UA, person_name

SOURCE = "state_tx"
SOURCE_NAME = "Texas HHSC OIG Medicaid Exclusion List"
URL = "https://oig.hhsc.state.tx.us/oigportal2/Exclusions/ctl/DOW/mid/384"
JURISDICTION = "TX"

TEXT_BUTTON = "dnn$ctr384$DownloadExclusionsFile$lb_DLoad_ExcFile"


def _download() -> str:
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": UA}) as c:
        page = c.get(URL)
        page.raise_for_status()
        form = {m.group(1): html.unescape(m.group(2)) for m in re.finditer(
            r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', page.text)}
        if "__VIEWSTATE" not in form or TEXT_BUTTON not in page.text:
            raise SystemExit(f"{SOURCE}: download form not found on {URL}")
        form.update(__EVENTTARGET=TEXT_BUTTON, __EVENTARGUMENT="")
        r = c.post(URL, data=form)
        r.raise_for_status()
        if "attachment" not in r.headers.get("content-disposition", ""):
            raise SystemExit(f"{SOURCE}: no file returned ({r.headers.get('content-type')})")
        return r.content.decode("cp1252")


def _d(s: str) -> str:
    return (s or "").strip()[:10]


def fetch():
    text = _download()
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    if not rows or "LastName" not in rows[0] or "ReinstatedDate" not in rows[0]:
        raise SystemExit(f"{SOURCE}: unexpected file layout: {list(rows[0]) if rows else 'empty'}")
    today = date.today().isoformat()
    out = []
    for r in rows:
        r = {k: (v or "").strip() for k, v in r.items() if k}
        reinstated = _d(r.get("ReinstatedDate"))
        if reinstated and reinstated <= today:
            continue
        company, last = r.get("CompanyName", ""), r.get("LastName", "")
        first, middle = r.get("FirstName", ""), r.get("MidInitial", "")
        row = {"npi": r.get("NPI", ""), "license": r.get("LicenseNumber", ""), "state": "TX",
               "excl_type": "Medicaid exclusion", "comments": r.get("WebComments", ""),
               "excl_date": _d(r.get("StartDate")), "reinstated_date": reinstated,
               "occupation": r.get("Occupation", ""), "added": _d(r.get("AddDate")),
               "eligible_to_reapply": _d(r.get("EligibleToReapplyDate"))}
        if last:
            row.update(name=person_name(first, middle, last), first=first, middle=middle, last=last)
            # CompanyName is usually "Last, First" again; otherwise it is the person's business.
            if company and not company.upper().startswith(last.upper()):
                row["affiliation"] = company
        elif company:
            row.update(name=company, business=company)
        else:
            continue
        out.append(row)
    latest = max((o["added"] for o in out if o.get("added")), default="")
    return (f"latest addition {latest}" if latest else ""), out
