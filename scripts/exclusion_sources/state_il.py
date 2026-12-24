"""Illinois HFS OIG: Provider Sanctions list (active sanctions).

The official list is a Power Pages portal (linked from the HFS page in URL)
whose "Export Data" button returns all active sanctions as one XLSX. This
module makes the same two calls the button makes: POST the view (with the
portal's anti-forgery token) to get a session key, then GET the file. The
page states "Sanctions Last Updated: <date>", used as list_as_of.

Names are listed "LAST FIRST MIDDLE" with no comma; see state_ny.split_listed_name.
"""

import base64
import html
import io
import json
import re
from datetime import date, timedelta

import httpx

from exclusion_sources._common import UA
from exclusion_sources.state_ny import name_rows

SOURCE = "state_il"
SOURCE_NAME = "Illinois HFS OIG Provider Sanctions List"
URL = "https://hfs.illinois.gov/oig/sanctionslist.html"
JURISDICTION = "IL"

PORTAL = "https://ilhfspartner3.dynamics365portals.us"
LIST_PAGE = PORTAL + "/sanctions/"

ENTITY_TYPES = {
    "GROUP", "PHARMACY", "LABORATORY", "INDEPENDENT LAB", "TAXICAB / LIVERY CO", "MEDICAR PROVIDER",
    "HOSPITAL", "GENERAL HOSPITAL", "CLINIC", "RURAL HEALTH CLINIC", "FED QLFY HEALTH CNTR",
    "HOME HEALTH AGENCY", "NURSING FACILITIES", "LTC FACILITY", "MENTALLY RETRD FCLTY",
    "AMBULANCE SERV PROV", "HOSPICE", "INDEPNDENT DIAGNOSTIC TESTING FAC",
}


def _xlsx_rows(content: bytes) -> list[dict]:
    # The portal's XLSX has a stylesheet openpyxl rejects; styles are not needed.
    import openpyxl
    import openpyxl.reader.excel as ex
    saved = ex.apply_stylesheet
    ex.apply_stylesheet = lambda *a, **k: None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        ex.apply_stylesheet = saved
    hdr = [str(c or "").strip() for c in rows[0]]
    return [dict(zip(hdr, r)) for r in rows[1:] if any(c not in (None, "") for c in r)]


def _date(v) -> str:
    if isinstance(v, (int, float)):  # Excel serial day number
        return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
    if hasattr(v, "date"):
        return v.date().isoformat()
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(v or ""))
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else str(v or "")


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _download() -> tuple[str, bytes]:
    with httpx.Client(timeout=300, follow_redirects=True, headers={"User-Agent": UA}) as c:
        page = c.get(LIST_PAGE)
        page.raise_for_status()
        m = re.search(r"Sanctions Last Updated:\s*(\d{1,2}/\d{1,2}/\d{4})", page.text)
        as_of = _date(m.group(1)) if m else ""
        grid = re.search(r"data-view-layouts='([^']*)'", page.text)
        if not grid:
            raise SystemExit(f"{SOURCE}: list view not found on {LIST_PAGE}")
        layout = json.loads(base64.b64decode(grid.group(1)))[0]
        links = layout["Configuration"].get("ViewActionLinks") or []
        export = next((a["URL"]["Path"] for a in links if a.get("Type") == 8 and a.get("URL")), None)
        if not export:
            raise SystemExit(f"{SOURCE}: Export Data action not found on {LIST_PAGE}")
        tok = c.get(PORTAL + "/_layout/tokenhtml")
        tok.raise_for_status()
        token = html.unescape(re.search(r'value="([^"]+)"', tok.text).group(1))
        body = {"viewName": layout.get("ViewName"), "columns": layout["Columns"],
                "base64SecureConfiguration": layout["Base64SecureConfiguration"],
                "sortExpression": layout.get("SortExpression"), "search": None, "filter": None,
                "metaFilter": None, "nlSearchFilter": None, "page": 1,
                "pageSize": int(layout["Configuration"].get("PageSize") or 100),
                "timezoneOffset": 0, "isDSTSupport": False, "isDSTObserved": False}
        r = c.post(PORTAL + export, json=body,
                   headers={"__RequestVerificationToken": token, "X-Requested-With": "XMLHttpRequest"})
        r.raise_for_status()
        key = r.json()
        if not key.get("success"):
            raise SystemExit(f"{SOURCE}: export refused: {str(key)[:200]}")
        f = c.get(PORTAL + export, params={"key": key["sessionKey"]})
        f.raise_for_status()
        return as_of, f.content


def fetch():
    as_of, content = _download()
    rows = _xlsx_rows(content)
    if not rows or "Provider Name" not in rows[0] or "Action Type" not in rows[0]:
        raise SystemExit(f"{SOURCE}: unexpected file layout: {list(rows[0]) if rows else 'empty'}")
    out = []
    for r in rows:
        ptype = _s(r.get("Provider Type"))
        base = {"license": _s(r.get("License #")), "npi": _s(r.get("NPI")),
                "state": _s(r.get("State")) or "IL",
                "excl_type": _s(r.get("Action Type")) or "Sanction",
                "excl_date": _date(r.get("Action Date")),
                "provider_type": ptype, "affiliation": _s(r.get("Affiliation")),
                "city": _s(r.get("City"))}
        out.extend(name_rows(_s(r.get("Provider Name")), ptype.upper() in ENTITY_TYPES, base))
    return as_of, out
