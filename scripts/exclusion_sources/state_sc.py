"""South Carolina: SC Medicaid Excluded/Terminated Providers (SCDHHS, monthly XLSX).

The page links one XLSX ("South Carolina Medicaid Excluded/Terminated
Providers (Updated <m/d/yyyy>)"); the file's first row repeats the date
("Reviewed and Updated <m/d/yyyy>"), which is list_as_of. Each row is either
"Excluded" or "Terminated for Cause" (kept as excl_type).

People are "Last, First Middle" (suffixes and credentials may sit between
commas, e.g. "Cox, III, Robert D." or "Greiss, MD, Tarek R."); names without a
comma, or with a business word after the comma ("..., LLC"), are businesses.
A name with "aka", "a.k.a.", "a/k/a", "dba" or "f/k/a" gives one row per name, so each
is matched. A nickname in parentheses goes to detail. The file repeats a
provider once per provider type; those rows are merged.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_sc"
SOURCE_NAME = "South Carolina Medicaid Excluded/Terminated Providers"
URL = "https://www.scdhhs.gov/fraud-waste-and-abuse"
JURISDICTION = "SC"

_LINK = re.compile(r'href="([^"]*/files/[^"]*Sanctioned[^"]*\.xlsx)"', re.I)
_UPDATED = re.compile(r"Updated\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)
_ALIAS = re.compile(r"\s+(?:a[./]?k[./]?a|f[./]?k[./]?a|d[./]?b[./]?a)\.?\s+", re.I)
_BIZ = re.compile(r"\b(LLC|L\.L\.C|INC|PLLC|P\.\s?C|PC|P\.\s?A|PA|CORP|CORPORATION|CO|LTD|LLP|LP|GROUP|"
                  r"SERVICES?|CENTER|CLINIC|PHARMACY|HOSPITAL|LAB|LABORATORY|ASSOCIATES)\b\.?", re.I)
_SUFFIX = {"JR", "SR", "II", "III", "IV"}
_CRED = {"MD", "DO", "DDS", "DMD", "DPM", "DC", "OD", "RN", "LPN", "NP", "APRN", "PA", "PA-C", "PHD",
         "PSYD", "LPC", "LCSW", "LMFT", "CRNA", "RPH", "PT", "OT", "CNA"}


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


def _party(name: str, person_hint: bool) -> dict:
    """'Last, [SUFFIX,] First Middle[, CRED]' -> person parts; otherwise a business.
    An alias with no comma ("Lisa F. Browning") is kept whole; it is a person
    if the primary name was."""
    nick = "; ".join(_clean(x) for x in re.findall(r"\(([^)]*)\)", name))
    name = _clean(re.sub(r"\([^)]*\)", " ", name)).strip(" ,")
    if "," not in name or _BIZ.search(name.split(",", 1)[1]):
        if person_hint and "," not in name:
            return {"name": name, "nickname": nick}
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
            "middle": middle, "last": last, "suffix": " ".join(suffix),
            "credential": " ".join(creds), "nickname": nick}


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("SC: sanctioned provider list link not found on the official page")
    r = get(urljoin(URL, m.group(1).replace("&amp;", "&")))
    rows = xlsx_rows(r.content)

    import io
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True).worksheets[0]
    head = " ".join(_clean(c) for row in ws.iter_rows(max_row=2, values_only=True) for c in row if c)
    hit = _UPDATED.search(head) or _UPDATED.search(re.sub(r"<[^>]+>", " ", page))
    as_of = datetime.strptime(hit.group(1), "%m/%d/%Y").date().isoformat() if hit else ""

    merged: dict[tuple, dict] = {}
    for row in rows:
        raw = _clean(row.get("Individual//Entity"))
        if not raw:
            continue
        ident = _clean(row.get("NPI"))
        npi = ident if re.fullmatch(r"\d{10}", ident) else ""
        names = [p for p in _ALIAS.split(raw) if p.strip()]
        primary = _party(names[0], False)
        is_person = "last" in primary
        state = _clean(row.get("State")).upper()[:2]
        for i, n in enumerate(names):
            party = primary if i == 0 else _party(n, is_person)
            rec = {
                **party,
                "npi": npi,
                "state": state or "SC",
                "excl_type": _clean(row.get("Excluded/Terminated")),
                "excl_date": _iso(row.get("Action Date")),
                "provider_type": _clean(row.get("Last Known Profession/Provider Type")),
                "city": _clean(row.get("City")),
                "listed_as": raw if len(names) > 1 else "",
            }
            # The file repeats a provider once per provider type: merge those rows.
            key = (rec["name"], npi, rec["excl_date"], rec["excl_type"], rec["state"])
            if key in merged:
                types = merged[key]["provider_type"].split("; ")
                if rec["provider_type"] and rec["provider_type"] not in types:
                    merged[key]["provider_type"] += "; " + rec["provider_type"]
            else:
                merged[key] = rec
    return (as_of or r.headers.get("last-modified", "")), list(merged.values())
