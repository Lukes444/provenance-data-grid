"""Missouri: MMAC Provider Sanctions / List of Terminations (Missouri Medicaid Audit & Compliance, XLSX).

The page links the list as an XLSX named for the date it runs through
("MMAC-Sanction-List-2026-10-31.xlsx"; the page links two identical copies);
that date is list_as_of. The page says the list holds providers terminated
since 2/3/2011 for conduct MMAC deemed potentially detrimental, and that not
every terminated provider is on it.

People are "LAST, FIRST MIDDLE" (suffixes and credentials may sit between
commas); names without a comma, or with a business word after the comma
("..., LLC"), are businesses. The file repeats a provider once per provider
type with the same NPI, date and reason; those rows are merged.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_mo"
SOURCE_NAME = "Missouri Medicaid (MMAC) Terminated Provider List"
URL = "https://mmac.mo.gov/providers/provider-sanctions/"
JURISDICTION = "MO"

_LINK = re.compile(r'href="([^"]*MMAC-Sanction-List-(\d{4}-\d{2}-\d{2})[^"]*\.xlsx)"', re.I)
_BIZ = re.compile(r"\b(LLC|L\.L\.C|INC|PLLC|P\.?C|P\.?A|CORP|CORPORATION|CO|LTD|LLP|LP|PSC|DBA|GROUP|"
                  r"SERVICES?|CENTER|CLINIC|PHARMACY|HOSPITAL|LAB|LABORATORY|ASSOCIATES)\b\.?", re.I)
_SUFFIX = {"JR", "SR", "II", "III", "IV"}
_CRED = {"MD", "DO", "DDS", "DMD", "DPM", "DC", "OD", "RN", "LPN", "NP", "APRN", "PA", "PA-C", "PHD",
         "PSYD", "LPC", "LCSW", "LMFT", "CRNA", "RPH", "PT", "OT"}
_NA = {"", "N/A", "NA"}


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _na(v) -> str:
    v = _clean(v)
    return "" if v.upper() in _NA else v


def _iso(v: str) -> str:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return _na(v)


def _party(name: str) -> dict:
    """'LAST, [SUFFIX,] FIRST MIDDLE[, CRED]' -> person parts; otherwise a business."""
    if "," not in name or _BIZ.search(name.split(",", 1)[1]):
        return {"name": name, "business": name}
    last, *rest = [p.strip() for p in name.split(",")]
    given, suffix, creds = [], [], []
    for chunk in rest:
        for t in chunk.split():
            u = t.upper().replace(".", "")
            (suffix if u in _SUFFIX else creds if u in _CRED else given).append(t)
    if not given:  # "First M. Last, DO": natural order with a trailing credential
        toks = last.split()
        given, last = toks[:-1], toks[-1] if toks else ""
    first = given[0] if given else ""
    middle = " ".join(given[1:])
    return {"name": person_name(first, middle, " ".join([last] + suffix)), "first": first,
            "middle": middle, "last": last, "suffix": " ".join(suffix), "credential": " ".join(creds)}


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("MO: sanction list link not found on the official page")
    r = get(urljoin(URL, m.group(1)))
    as_of = m.group(2)
    merged: dict[tuple, dict] = {}
    for row in xlsx_rows(r.content):
        name = _clean(row.get("PROVIDER NAME"))
        if not name:
            continue
        ident = _na(row.get("NPI"))
        npi = ident if re.fullmatch(r"\d{10}", ident) else ""
        rec = {
            **_party(name),
            "npi": npi,
            "license": _na(row.get("LICENSE #")),
            "state": "MO",
            "excl_type": _clean(row.get("TERMINATION REASON")),
            "excl_date": _iso(row.get("TERM DATE")),
            "provider_type": _clean(row.get("PROV TYPE/SPECIALTY")),
            "npi_as_published": "" if npi else ident,
        }
        key = (rec["name"], npi, rec["excl_date"], rec["excl_type"])
        if key in merged:
            types = merged[key]["provider_type"].split("; ")
            if rec["provider_type"] and rec["provider_type"] not in types:
                merged[key]["provider_type"] += "; " + rec["provider_type"]
        else:
            merged[key] = rec
    return (as_of or r.headers.get("last-modified", "")), list(merged.values())
