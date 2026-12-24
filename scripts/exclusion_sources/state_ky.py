"""Kentucky: KY Medicaid Terminated and Excluded Provider List (CHFS / DMS, monthly XLSX).

The page links the list as PDF and Excel; the Excel file is loaded. Its first
cell says "Updated: <Month D, YYYY>", which is the list date. People have a
first name; practices have "N/A" there and the practice in the last-name
column. Credentials after a comma in the last name ("Young, MD") go to detail.
A note in parentheses or after "Owner(s):" in a practice name goes to detail
and is not indexed (the KY list excludes the practice; owners excluded by
HHS/OIG are on LEIE). Cells with several NPIs give one row per NPI. The page
says a termination stays in effect until the provider is removed from the
list, so every row is current.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_ky"
SOURCE_NAME = "Kentucky Medicaid Terminated and Excluded Provider List"
URL = "https://www.chfs.ky.gov/agencies/dms/dpi/pe/Pages/terminated.aspx"
JURISDICTION = "KY"

_LINK = re.compile(r'href="([^"]*\.xlsx)"', re.I)
_UPDATED = re.compile(r"Updated:\s*([A-Za-z]+)\.?\s+(\d{1,2}),\s*(\d{4})")
_CRED = {"MD", "DO", "DMD", "DDS", "RN", "ARNP", "APRN", "CRNA", "PA", "PA-C", "LPN", "PT", "DPM",
         "DC", "OD", "PHD", "PSYD", "LCSW", "LPCC", "LMFT", "NP", "PHARMD", "RPH"}
_NA = {"", "N/A", "NA"}


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return "" if v.upper() in _NA else v


def _na(v) -> str:
    v = _clean(v)
    return "" if v.upper() in _NA else v


def _as_of(first_cell: str) -> str:
    m = _UPDATED.search(first_cell)
    if not m:
        return ""
    mon, day, year = m.groups()
    try:
        return datetime.strptime(f"{mon[:3]} {day} {year}", "%b %d %Y").date().isoformat()
    except ValueError:
        return ""


def _split_note(name: str) -> tuple[str, str]:
    """'X (Sunbelt Radiology)' / 'X Owner: Y' -> ('X', note)."""
    notes = re.findall(r"\(([^)]*)\)", name)
    name = re.sub(r"\([^)]*\)", " ", name)
    m = re.search(r"\bOwners?\s*:", name, re.I)
    if m:
        notes.append(name[m.start():])
        name = name[:m.start()]
    return _clean(name).strip(" ,"), "; ".join(_clean(n) for n in notes if _clean(n))


def fetch():
    page = get(URL).text
    m = next((x for x in _LINK.finditer(page) if "TerminationList" in x.group(1)), None)
    if not m:
        raise RuntimeError("KY: Excel download link not found on the official page")
    r = get(urljoin(URL, m.group(1)))

    import io
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True).worksheets[0]
    first_cell = _clean(next(ws.iter_rows(max_row=1, values_only=True))[0])
    as_of = _as_of(first_cell)

    out = []
    for row in xlsx_rows(r.content):
        first = _na(row.get("First Name"))
        raw_last = _clean(row.get("Last Name or Practice Name"))
        if not raw_last:
            continue
        base, note = _split_note(raw_last)
        if first:
            parts = [p.strip() for p in base.split(",")]
            last = parts[0]
            creds = [p for p in parts[1:] if p.upper().replace(".", "") in _CRED]
            extra = [p for p in parts[1:] if p not in creds]
            last = " ".join([last] + extra)
            fparts = first.split()
            rec = {"name": person_name(fparts[0] if fparts else "", " ".join(fparts[1:]), last),
                   "first": fparts[0] if fparts else "", "middle": " ".join(fparts[1:]),
                   "last": last, "credential": ", ".join(creds)}
        else:
            rec = {"name": base, "business": base}
        lic = _na(row.get("License"))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", lic):
            lic = ""  # one license cell was turned into a date by Excel; not a license number
        raw_npi = _na(row.get("NPI"))
        npis = [n for n in re.findall(r"\d+", raw_npi) if len(n) == 10] or [""]
        timeframe = _na(row.get("Timeframe of Term/Exclusion"))
        for npi in npis:
            out.append({
                **rec,
                "npi": npi,
                "license": lic,
                "state": "KY",
                "excl_type": _na(row.get("Reason for Term/Exclusion")),
                "excl_date": _iso(row.get("Effective Date")),
                "timeframe": timeframe,
                "note": note,
                "npi_as_published": "" if npis != [""] else raw_npi,  # e.g. a 9-digit value
            })
    return (as_of or r.headers.get("last-modified", "")), out
