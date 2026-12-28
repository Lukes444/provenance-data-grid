"""Maine: MaineCare Monthly Provider Exclusion Report (Maine DHHS, Office of MaineCare
Services, Program Integrity; monthly XLSX, report PI0008-PM).

The DHHS Program Integrity page sends people to the MaineCare portal's public
document library "Monthly Provider Exclusion Report". The library has one
folder per month ("December 2026"); each holds the report as XLSX and PDF.
The folder list and file names are embedded as JSON in the library pages (no
login, no script needed). The newest folder by name is used.

The report says it "will contain a list of all excluded providers", is
generated monthly "and may not include providers excluded within the last
thirty days" (the portal's Provider Exclusion Check name search covers those;
it is not read). list_as_of is the report's "AS of" date.

Columns: Provider Last Name, First Name, MI, up to four alias name pairs,
Provider Type, State Exclusion Start Date. Rows with no first name are
organizations. Each alias becomes an extra row with detail.alias_of; alias
name order in the file is not consistent, so aliases are kept as written
(matching ignores word order). An alias that gives only a surname (or only a
given name) is paired both ways with the listed name, because the file's
alias columns are not reliable ("Kristin" appears under Alias Last Name);
"N/A" aliases are skipped.
No NPI or license number is published.
"""

import io
import json
import re
from datetime import date, datetime
from urllib.parse import quote

from exclusion_sources._common import get, person_name

SOURCE = "state_me"
SOURCE_NAME = "Maine MaineCare Monthly Provider Exclusion Report"
URL = "https://www.maine.gov/dhhs/oms/providers/program-integrity"
JURISDICTION = "ME"

LIBRARY = "https://mainecare.maine.gov/SPDocumentLibrary/DocumentLibrary/"
ROOT_FOLDER = "Monthly Provider Exclusion Report"
_DATA = re.compile(r'"data":\{"Data":(\[.*?\])\s*,\s*"Total"', re.S)
_AS_OF = re.compile(r"AS of\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)
HEADER = ["Provider Last Name", "Provider First Name", "Provider MI", "Provider Type",
          "State Exclusion Start Date"]


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _items(url: str) -> list[dict]:
    m = _DATA.search(get(url).text)
    if not m:
        raise RuntimeError(f"ME: document list not found in {url}")
    return json.loads(m.group(1))


def _month(name: str) -> date | None:
    try:
        return datetime.strptime(_clean(name), "%B %Y").date()
    except ValueError:
        return None


def _iso(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    v = _clean(v)
    try:
        return datetime.strptime(v, "%m/%d/%Y").date().isoformat()
    except ValueError:
        return v


def fetch():
    folders = [f for f in _items(LIBRARY + quote(ROOT_FOLDER))
               if f.get("Type") == "folder" and _month(f.get("Name", ""))]
    if not folders:
        raise RuntimeError("ME: no monthly folders in the document library")
    latest = max(folders, key=lambda f: _month(f["Name"]))
    folder_path = f"{ROOT_FOLDER}--{latest['Name']}"
    files = [f for f in _items(LIBRARY + quote(folder_path)) if f.get("Name", "").lower().endswith(".xlsx")]
    if not files:
        raise RuntimeError(f"ME: no XLSX in folder {latest['Name']}")
    r = get(LIBRARY + quote(folder_path) + "/" + quote(files[0]["Name"]))

    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True).worksheets[0]
    raw = [list(row) for row in ws.iter_rows(values_only=True)]
    as_of = ""
    hdr_i = None
    for i, row in enumerate(raw):
        cells = [_clean(c) for c in row]
        if not as_of:
            for c in cells:
                m = _AS_OF.search(c)
                if m:
                    as_of = _iso(m.group(1))
        if "Provider Last Name" in cells:
            hdr_i = i
            break
    if hdr_i is None:
        raise SystemExit(f"{SOURCE}: header row not found")
    hdr = [_clean(c) for c in raw[hdr_i]]
    missing = [h for h in HEADER if h not in hdr]
    if missing:
        raise SystemExit(f"{SOURCE}: unexpected file layout, missing {missing}")
    col = {h: hdr.index(h) for h in hdr if h}
    alias_cols = []
    for n in range(1, 10):
        lk, fk = f"Alias Last Name {n}", f"Alias First Name {n}"
        if lk in col and fk in col:
            alias_cols.append((col[lk], col[fk]))

    out = []
    for row in raw[hdr_i + 1:]:
        cells = [_clean(c) for c in row]
        last, first = cells[col["Provider Last Name"]], cells[col["Provider First Name"]]
        mi = cells[col["Provider MI"]]
        if not last or last.lower() == "end of report":
            continue
        base = {"state": "ME", "excl_type": "MaineCare exclusion",
                "excl_date": _iso(row[col["State Exclusion Start Date"]]),
                "provider_type": cells[col["Provider Type"]]}
        if first:
            primary = {**base, "name": person_name(first, mi, last), "first": first, "middle": mi,
                       "last": last}
        else:
            primary = {**base, "name": last, "business": last}
        out.append(primary)
        seen = {primary["name"].upper()}
        for lc, fc in alias_cols:
            al, af = (x if x.upper().strip(".") not in ("N/A", "NA", "NONE") else "" for x in (cells[lc], cells[fc]))
            if not (al or af):
                continue
            if first and not (al and af):
                # A lone alias name: the file's columns are not reliable (given names
                # appear under "Last Name" and the reverse), so pair it both ways with
                # the listed name ("Brown" for Lori Bourgoin -> Lori Brown, Brown Bourgoin).
                x = al or af
                if x.upper() in (first.upper(), last.upper()):
                    continue
                variants = [person_name(first, "", x), person_name(x, "", last)]
            elif al.upper() == af.upper():
                continue  # "Brady Brady": nothing to add
            else:
                variants = [person_name(af, "", al)]
            for alias in variants:
                if alias.upper() not in seen:
                    seen.add(alias.upper())
                    out.append({**base, "name": alias, "alias_of": primary["name"]})
    return as_of or files[0].get("TimeLastModified", "")[:10], out
