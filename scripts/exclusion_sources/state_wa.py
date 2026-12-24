"""Washington: HCA Provider Termination and Exclusion List (Apple Health / Medicaid, XLSX).

The page links two XLSX files: HCA's list (termination-exclusion.xlsx) and a
short DSHS list (termination-exclusion-dshs.xlsx); both are loaded. A name cell
can hold several lines (a practice, its other names, and the provider, or a
"dba"); each line becomes its own row with the same IDs and date. Cells can
hold several NPIs and WA ProviderOne ("P1") IDs: one row per NPI so NPI lookups
find every one, P1 IDs go to detail.
"""

import io
import re
from datetime import datetime
from urllib.parse import urljoin

import openpyxl

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_wa"
SOURCE_NAME = "Washington HCA Provider Termination and Exclusion List"
URL = ("https://www.hca.wa.gov/billers-providers-partners/become-apple-health-provider/"
       "provider-termination-and-exclusion-list")
JURISDICTION = "WA"

_LINK = re.compile(r'href="([^"]*/termination-exclusion(?:-dshs)?\.xlsx)"', re.I)
_UPDATED = re.compile(r"Updated\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)
# Credentials that trail a person's name in this file ("Adams, Brandon MD").
_CRED = {"MD", "DO", "DDS", "DMD", "DN", "ARNP", "PA", "PAC", "PA-C", "LMHC", "LPN", "RN", "PHD", "DC",
         "LD", "ML", "SUDP", "DPM", "OT", "PSY", "RPH", "PT", "OD", "MW", "LMFT", "CNA", "AUD", "LMP",
         "LICSW", "LCSW", "ND", "NP", "CDP", "PHARMD", "DPT", "LAC", "CRNA", "OTR", "EMT", "LASW",
         "MSW", "NAC", "HCA", "LPC", "MA", "MA-C", "AP", "CP", "PSYD", "LM", "DVM", "SLP", "RD",
         "CMHC", "RCP", "EMT-P", "AAC", "SW", "MHC"}
_SUFFIX = {"JR", "SR", "II", "III", "IV"}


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


def _names(cell: str) -> list[str]:
    """Split a name cell into one name per party (lines, and 'DBA' / 'dba:')."""
    parts = []
    for line in str(cell or "").replace("\xa0", " ").splitlines():
        for p in re.split(r"\bd\.?b\.?a\.?\b:?", line, flags=re.I):
            p = _clean(p).strip("/ ,")
            if p:
                parts.append(p)
    return parts


def _person(name: str) -> dict:
    """'Last, First Middle CRED' -> parts. Names without a comma are businesses."""
    if "," not in name or re.search(r"\b(LLC|INC|PLLC|PS|PC|CORP|CLINIC|PHARMACY)\b", name, re.I):
        return {"name": name, "business": name}
    last, rest = name.split(",", 1)
    toks = [t for t in re.split(r"[\s,/]+", rest) if t]
    creds, suffix = [], []
    while toks:
        t = toks[-1].upper().replace(".", "")
        if t in _CRED:
            creds.insert(0, toks.pop())
        elif t in _SUFFIX:
            suffix.insert(0, toks.pop())
        else:
            break
    first = toks[0] if toks else ""
    middle = " ".join(toks[1:])
    last = last.strip()
    return {"name": person_name(first, middle, " ".join([last] + suffix)), "first": first,
            "middle": middle, "last": last, "suffix": " ".join(suffix), "credential": " ".join(creds)}


def _ids(cell: str) -> tuple[list[str], list[str]]:
    text = _clean(cell)
    p1 = re.findall(r"P1\s*-?\s*(\d+)", text, re.I)
    text = re.sub(r"P1\s*-?\s*\d+", " ", text, flags=re.I)
    nums = re.findall(r"\d+", text)
    npis = [n for n in nums if len(n) == 10 and n[0] in "12"]
    other = [n for n in nums if n not in npis]
    return npis, p1 + other


def fetch():
    page = get(URL).text
    links = list(dict.fromkeys(_LINK.findall(page)))
    if not any(not l.endswith("-dshs.xlsx") for l in links):
        raise RuntimeError("WA: HCA list link not found on the official page")
    as_of, out = "", []
    for link in links:
        r = get(urljoin(URL, link))
        dshs = link.endswith("-dshs.xlsx")
        if not dshs:
            ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True).worksheets[0]
            for top in ws.iter_rows(max_row=3, values_only=True):
                m = next((_UPDATED.search(str(c)) for c in top if c and _UPDATED.search(str(c))), None)
                if m:
                    as_of = datetime.strptime(m.group(1), "%m/%d/%Y").date().isoformat()
                    break
            as_of = as_of or r.headers.get("last-modified", "")
        for row in xlsx_rows(r.content):
            row = {_clean(k): v for k, v in row.items()}
            if dshs:
                npis, other = [], [_clean(row.get("P1 ID"))] if _clean(row.get("P1 ID")) else []
                lic, action = _clean(row.get("DSHS License Number")), "DSHS termination/exclusion"
            else:
                npis, other = _ids(row.get("NPI # or P1 #"))
                lic, action = _clean(row.get("License #")), _clean(row.get("Action"))
            date = _iso(row.get("Date of Exclusion"))
            for nm in _names(row.get("Name")):
                base = _person(nm)
                for npi in npis or [""]:
                    out.append({**base, "npi": npi, "license": lic, "state": "WA",
                                "excl_type": action, "excl_date": date,
                                "other_ids": ", ".join(other),
                                "list": "DSHS" if dshs else "HCA"})
    return as_of, out
