"""North Carolina: NC Medicaid State Excluded Provider List (NCDHHS, monthly XLSX).

The page links one XLSX ("State Excluded Provider List - Updated <date>").
Only the "EXCLUDED ENTITY" and its NPI/atypical ID are excluded; the file says
the names in "OWNERSHIP" are not excluded unless listed as an excluded entity,
so ownership goes to detail only (not indexed for name matching).
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, xlsx_rows

SOURCE = "state_nc"
SOURCE_NAME = "North Carolina Medicaid State Excluded Provider List"
URL = "https://medicaid.ncdhhs.gov/providers/excluded-providers"
JURISDICTION = "NC"

_LINK = re.compile(r'href="([^"]*state-excluded-provider-list/download[^"]*)"', re.I)
_UPDATED = re.compile(r"State Excluded Provider List\s*-\s*Updated\s+([A-Za-z]+)\.?\s+(\d{1,2}),\s*(\d{4})")


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y", "%Y%m%d"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return v


def _page_date(html: str) -> str:
    m = _UPDATED.search(re.sub(r"<[^>]+>", " ", html))
    if not m:
        return ""
    mon, day, year = m.groups()
    try:
        return datetime.strptime(f"{mon[:3]} {day} {year}", "%b %d %Y").date().isoformat()
    except ValueError:
        return ""


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("NC: download link not found on the official page")
    r = get(urljoin(URL, m.group(1).replace("&amp;", "&")))
    out = []
    for row in xlsx_rows(r.content):
        name = _clean(row.get("EXCLUDED ENTITY"))
        if not name:
            continue
        ident = _clean(row.get("NPI/ATYPICAL ID (EXCLUDED)"))
        ids = re.findall(r"\d+", ident)
        npis = [i for i in ids if len(i) == 10] or [""]
        atypical = [i for i in ids if len(i) != 10]
        state = _clean(row.get("STATE")).upper()[:2] or "NC"
        owner = _clean(row.get("OWNERSHIP"))
        for npi in npis:
            out.append({
                "name": name,
                "npi": npi,
                "state": state,
                "excl_type": _clean(next((v for k, v in row.items() if k.startswith("REASON FOR EXCLUSION")), "")),
                "excl_date": _iso(row.get("EFFECTIVE DATE")),
                "atypical_id": ", ".join(atypical),
                "city": _clean(row.get("CITY")),
                # Informational only: owners are not excluded unless listed as an entity.
                "ownership": "" if owner == name else owner,
            })
    return (_page_date(page) or r.headers.get("last-modified", "")), out
