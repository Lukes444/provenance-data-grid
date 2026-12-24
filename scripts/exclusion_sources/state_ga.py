"""Georgia: DCH Office of Inspector General Medicaid Exclusion List (monthly XLSX).

The page links the current file as /document/document/oig-exclusions-list<month-year>/download;
the link changes every month, so it is read from the page. The page says all
exclusions stay in effect until removed from the list. Where a row has both a
person and a business name, the person is the excluded party and the business
(employer or owned business) goes to detail only. DOB is not kept.
"""

import io
import re
from datetime import datetime
from urllib.parse import urljoin

import openpyxl

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_ga"
SOURCE_NAME = "Georgia DCH OIG Medicaid Exclusion List"
URL = "https://dch.georgia.gov/office-inspector-general/georgia-oig-exclusions-list"
JURISDICTION = "GA"

_LINK = re.compile(r'href="([^"]*/document/document/oig-exclusions-list[^"]*/download)"', re.I)
_AS_OF = re.compile(r"as of\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y%m%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return ""  # unparseable (a few rows read like YYYYDDMM); raw value kept in detail


def fetch():
    m = _LINK.search(get(URL).text)
    if not m:
        raise RuntimeError("GA: download link not found on the official page")
    r = get(urljoin(URL, m.group(1)))
    rows = xlsx_rows(r.content)
    # The title cell above the header says "...List of Excluded Individuals and Entities as of MM/DD/YYYY".
    as_of = ""
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True).worksheets[0]
    for top in ws.iter_rows(max_row=3, values_only=True):
        hit = next((_AS_OF.search(str(c)) for c in top if c and _AS_OF.search(str(c))), None)
        if hit:
            as_of = datetime.strptime(hit.group(1), "%m/%d/%Y").date().isoformat()
            break
    out = []
    for row in rows:
        first, middle, last = (_clean(row.get(k)) for k in ("FIRST NAME", "MIDDLE NAME", "LAST NAME"))
        biz = _clean(row.get("BUSINESS NAME"))
        person = person_name(first, middle, last)
        if not (person or biz):
            continue
        npi = re.sub(r"\D", "", _clean(row.get("NPI")))
        out.append({
            "name": person or biz,
            "first": first, "middle": middle, "last": last,
            "business": "" if person else biz,
            "npi": npi if len(npi) == 10 else "",
            "state": _clean(row.get("STATE")).upper()[:2] or "GA",
            "excl_type": "Georgia Medicaid exclusion",
            "excl_date": _iso(row.get("SANCDATE")),
            "sancdate_as_published": "" if _iso(row.get("SANCDATE")) else _clean(row.get("SANCDATE")),
            "provider_type": _clean(row.get("GENERAL")),
            "affiliated_business": biz if person else "",
        })
    return (as_of or r.headers.get("last-modified", "")), out
