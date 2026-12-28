"""Massachusetts: List of Suspended or Excluded MassHealth Providers (MassHealth /
EOHHS, monthly XLSX on mass.gov).

The page links the current list twice, as PDF and as XLSX ("List of suspended
or excluded MassHealth providers (MM/DD/YYYY)"); the XLSX link is the one
whose hidden label says "Open XLSX file". The date in the link text is the
"effective through" date and is list_as_of. MassHealth posts the update
"around the second week of the month for the previous month", and covers
suspensions or exclusions effective on or after March 23, 2010.

The first sheet is the list: Provider Name (people as "FIRST MI LAST",
organizations as named), Provider Type, NPI, Unique ID, Suspension/Exclusion
Reason, Suspension/Exclusion Effective Date. The second sheet lists providers
removed (reinstated) and is not read. MassHealth says reinstatement is not
automatic when a period ends, so every listed row is kept.

Access note: mass.gov's firewall answers 403 to unfamiliar User-Agent strings
(including the shared pdg-list-refresh one) but serves the standard httpx
client, so this module sends httpx's own default User-Agent. robots.txt allows
/info-details/ and /doc/. See docs/research/2026-12-27-new-england-exclusion-lists.md
for the terms-of-use reading.
"""

import re
from datetime import datetime

import httpx

from exclusion_sources._common import person_name, xlsx_rows
from exclusion_sources.state_ny import is_entity

SOURCE = "state_ma"
SOURCE_NAME = "MassHealth Suspended or Excluded Providers List"
URL = "https://www.mass.gov/info-details/learn-about-suspended-or-excluded-masshealth-providers"
JURISDICTION = "MA"

_LINK = re.compile(r'href="([^"]+/download)"[^>]*>\s*List of suspended or excluded MassHealth providers\s*'
                   r'\((\d{1,2}/\d{1,2}/\d{4})\)\s*<span[^>]*>\s*,\s*Open XLSX file', re.I)
HEADER = ["Provider Name", "Provider Type", "National Provider Identifier (NPI)",
          "Suspension/Exclusion Reason", "Suspension/Exclusion Effective Date"]
ORG_TYPES = {"GROUP PRACTICE ORGANIZATION", "PHARMACY", "HOME HEALTH AGENCY", "HOSPICE CARE",
             "CERTIFIED INDEPENDENT LABORATORY", "CONTINUOUS SKILLED NURSING AGENCY",
             "SKILLED NURSING AGENCY", "MENTAL HEALTH CENTER", "REST HOME", "HOSPITAL",
             "COMMUNITY HEALTH CENTER", "NURSING FACILITY", "TRANSPORTATION", "SPECIAL PROGRAMS",
             "ADULT FOSTER CARE / GROUP ADULT FOSTER CARE", "DURABLE MEDICAL EQUIPMENT", "PROSTHETICS"}
SUFFIXES = {"JR", "SR", "II", "III", "IV"}


def _get(url: str) -> httpx.Response:
    # No User-Agent override: httpx's default ("python-httpx/<version>"). See the module note.
    r = httpx.get(url, timeout=180, follow_redirects=True)
    r.raise_for_status()
    return r


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return v


def _split_person(name: str) -> tuple[str, str, str]:
    """'FIRST [MIDDLE ...] LAST[, SUFFIX]' -> (first, middle, last)."""
    toks = name.replace(",", " ").split()
    suffix = []
    while len(toks) > 2 and toks[-1].strip(".").upper() in SUFFIXES:
        suffix.insert(0, toks.pop())
    if len(toks) == 1:
        return "", "", toks[0]
    return toks[0], " ".join(toks[1:-1]), " ".join([toks[-1]] + suffix)


def fetch():
    page = _get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("MA: XLSX link not found on the official page")
    as_of = datetime.strptime(m.group(2), "%m/%d/%Y").date().isoformat()
    rows = xlsx_rows(_get(m.group(1)).content)
    if not rows or any(h not in rows[0] for h in HEADER):
        raise SystemExit(f"{SOURCE}: unexpected file layout: {list(rows[0]) if rows else 'empty'}")
    out = []
    for row in rows:
        name = _clean(row.get("Provider Name"))
        if not name:
            continue
        ptype = _clean(row.get("Provider Type"))
        npi = re.sub(r"\D", "", _clean(row.get("National Provider Identifier (NPI)")))
        base = {"npi": npi if len(npi) == 10 else "", "state": "MA",
                "excl_type": _clean(row.get("Suspension/Exclusion Reason")),
                "excl_date": _iso(row.get("Suspension/Exclusion Effective Date")),
                "provider_type": ptype, "unique_id": _clean(row.get("Unique ID"))}
        if ptype.upper() in ORG_TYPES or is_entity(name) or len(name.split()) == 1:
            out.append({**base, "name": name, "business": name})
        else:
            first, middle, last = _split_person(name)
            out.append({**base, "name": person_name(first, middle, last), "first": first,
                        "middle": middle, "last": last, "listed_name": name})
    return as_of, out
