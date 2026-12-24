"""Arizona: AHCCCS State Exclusion List (AHCCCS OIG, XLSX).

The page links one XLSX ("Current Provider Exclusions (Effective <m/d/yyyy>)");
that date is list_as_of. Columns: NPI, Provider Name, Exclusion Effective
Date, Exclusion End Date. The page says reinstatement is not automatic after
the end date (the provider must apply), and that rescinded exclusions are
removed from the list, so every row is kept and the end date goes to detail
(it is not a reinstatement date).

The NPI column holds an NPI, or "SSN"/"TIN" where AHCCCS withholds the
identifier (people and entities without an NPI), or other text; only 10-digit
NPIs are kept (one row per NPI). Names are one string as published.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, xlsx_rows

SOURCE = "state_az"
SOURCE_NAME = "Arizona AHCCCS State Exclusion List"
URL = "https://www.azahcccs.gov/Fraud/Providers/StateExclusionList.html"
JURISDICTION = "AZ"

_LINK = re.compile(r'href="([^"]*StateExclusion[^"]*\.xlsx)"', re.I)
_EFFECTIVE = re.compile(r"Current Provider Exclusions\s*\(Effective\s*(\d{1,2}/\d{1,2}/\d{4})\)", re.I)


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ").replace(" ", " ")).strip()


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return v


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("AZ: exclusion spreadsheet link not found on the official page")
    r = get(urljoin(URL, m.group(1)))
    hit = _EFFECTIVE.search(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))
    as_of = datetime.strptime(hit.group(1), "%m/%d/%Y").date().isoformat() if hit else ""
    out = []
    for row in xlsx_rows(r.content):
        name = _clean(row.get("Provider Name"))
        if not name:
            continue
        ident = _clean(row.get("NPI"))
        npis = [n for n in re.findall(r"\d+", ident) if len(n) == 10] or [""]
        id_note = ident.upper() if ident.upper() in ("SSN", "TIN") else ""
        for npi in npis:
            out.append({
                "name": name,
                "npi": npi,
                "state": "AZ",
                "excl_type": "AHCCCS state exclusion (A.A.C. R9-22-1802)",
                "excl_date": _iso(row.get("Exclusion Effective Date")),
                "exclusion_end": _iso(row.get("Exclusion End Date")),
                "identifier_withheld": id_note,
            })
    return (as_of or r.headers.get("last-modified", "")), out
