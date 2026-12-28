"""New York OMIG: Medicaid exclusion list (daily; Excel export of the full list).

The file has one name column. People are listed "LAST FIRST MIDDLE [credential]"
with no comma, so the split into first/middle/last is a best guess (the name
as listed is kept in detail.listed_name; matching ignores word order anyway).
"AKA/DBA" names become extra rows with detail.alias_of.

split_listed_name() and is_entity() are also used by state_il.py.
"""

import re

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_ny"
SOURCE_NAME = "New York OMIG Medicaid Exclusion List"
URL = "https://omig.ny.gov/medicaid-fraud/medicaid-exclusions"
JURISDICTION = "NY"

FILE_URL = "https://apps.omig.ny.gov/exclusions/exporttoexcel.aspx"
# Small page (exclusions of the last 30 days) that states when the data was last updated.
SHORTLIST_URL = "https://apps.omig.ny.gov/exclusions/shortlist.aspx"

ALIAS_SPLIT = re.compile(r"\s+(?:AKA/DBA|A/K/A|AKA|D/B/A|DBA|F/K/A|FKA)\s+", re.I)
ENTITY_WORDS = re.compile(
    r"&|\b(INC|INCORPORATED|LLC|L\.L\.C|LLP|LTD|CORP|CORPORATION|CO|COMPANY|P\.?C|PLLC|PSC|"
    r"GROUP|PHARMACY|PHCY|DRUGS?|APOTHECARY|CENTERS?|CENTRE|CNTR|SERVICES?|CLINICS?|HOSPITAL|"
    r"HEALTH|HEALTHCARE|MEDICAL|DENTAL|SUPPLY|SUPPLIES|SUPPLIER|EQUIPMENT|TRANSPORTATION|TRANS|"
    r"TRANSPORT|AMBULANCE|AMBULETTE|MEDICAR|MEDICAB|LAB|LABS|LABORATORY|LABORATORIES|"
    r"DIAGNOSTICS?|ASSOCIATES|ASSOC|CARE|HOMES?|AGENCY|ENTERPRISES?|ENT|SOLUTIONS|MANAGEMENT|"
    r"FOUNDATION|INSTITUTE|PHYSICIANS|PHARMACEUTICALS?|NURSING|REHAB|REHABILITATION|THERAPY|"
    r"SYSTEMS|DME|RX|CAB|TAXI|LIVERY|TRAVEL|SCHOOL|ACADEMY|COUNSELING|MARKETING|TRUST|PARTNERS|"
    r"OPTICAL|VISION|IMAGING|NETWORK|LIVING|RESIDENTIAL|WELLNESS|BILLING|CONSULTING|SURGICAL|"
    r"ORTHOTICS|MOBILITY|PROVIDERS|PRACTICE|SHOP|STORE|MART|DELIVERY)\b", re.I)
# Provider types (last word) that describe an organization, unless the type starts "Owner".
NY_ENTITY_TYPE_WORDS = {
    "PRACTICE", "BUSINESS", "COMPANY", "AGENCY", "CENTER", "CLINIC", "GROUP", "PHARMACY",
    "LABORATORY", "FACILITY", "HOSPICE", "CORPORATION", "SERVICES", "SERVICE", "DAYCARE",
    "CARE", "RADIOLOGY", "SUPPLIER", "DISTRIBUTOR", "SCHOOL", "INTERNET", "HOME",
}
CREDENTIALS = {"MD", "DO", "DDS", "DMD", "DPM", "RN", "LPN", "LVN", "PA", "NP", "PHD", "DC", "OD",
               "RPH", "PT", "LCSW", "LMSW", "CNA", "PSYD", "DVM", "LMT", "CRNA", "PAC", "MSW"}
SUFFIXES = {"JR", "SR", "II", "III", "IV", "V"}
PARTICLES = {"DE", "DEL", "DELA", "DELLA", "DA", "DI", "DU", "DOS", "LA", "LE", "VAN", "VON", "ST",
             "MC", "MAC", "EL", "AL", "BEN", "BIN", "ABU"}


def is_entity(name: str, entity_type: bool = False) -> bool:
    return entity_type or bool(ENTITY_WORDS.search(name or ""))


def split_listed_name(listed: str) -> tuple[str, str, str, str]:
    """'LAST FIRST MIDDLE [SUFFIX] [CREDENTIAL]' (or 'LAST, FIRST ...') ->
    (first, middle, last, credential). Best guess for multi-word last names."""
    s = re.sub(r"\b([A-Z])\.\s?([A-Z])\.(?=\s|,|$)", r"\1\2", (listed or "").upper())  # M. D. -> MD
    s = " ".join(t.strip("-") for t in s.replace(".", " ").split() if t.strip("-"))
    if "," in s:
        last, rest = s.split(",", 1)
        last_t, toks = last.split(), rest.replace(",", " ").split()
    else:
        toks = s.split()
        if not toks:
            return "", "", "", ""
        n = 1
        while n < len(toks) - 1 and toks[n - 1] in PARTICLES:
            n += 1
        last_t, toks = toks[:n], toks[n:]
    cred = [t for t in toks if t in CREDENTIALS]
    if len(toks) - len(cred) >= 1:
        toks = [t for t in toks if t not in CREDENTIALS]
    else:
        cred = []
    suffix = [t for t in toks if t in SUFFIXES]
    toks = [t for t in toks if t not in SUFFIXES]
    # A lone trailing "V" right after the first name is a middle initial, not
    # "the fifth" ("PASACRETA, JEANNIE V" is Jeannie V. Pasacreta).
    if suffix == ["V"] and len(toks) == 1:
        toks, suffix = toks + ["V"], []
    first = toks[0] if toks else ""
    middle = " ".join(toks[1:])
    last = " ".join(last_t + suffix)
    return first, middle, last, " ".join(cred)


def name_rows(listed: str, entity_type: bool, base: dict) -> list[dict]:
    """Rows for one listed name: the primary name plus one row per AKA/DBA name."""
    parts = [p.strip(" ,;-") for p in ALIAS_SPLIT.split(listed or "") if p.strip(" ,;-")]
    if not parts:
        return []
    out = []
    for i, part in enumerate(parts):
        row = dict(base)
        if i == 0:
            if is_entity(part, entity_type):
                row.update(name=" ".join(part.split()), business=" ".join(part.split()))
            else:
                first, middle, last, cred = split_listed_name(part)
                row.update(name=person_name(first, middle, last) or part,
                           first=first, middle=middle, last=last)
                if cred:
                    row["credential"] = cred
            row["listed_name"] = " ".join(listed.split())
        else:
            # Alias order is not consistent (often FIRST LAST); keep it as written.
            alias = " ".join(part.split())
            row.update(name=alias, alias_of=out[0]["name"])
            if is_entity(alias):
                row["business"] = alias
        out.append(row)
    return out


def _ny_entity_type(ptype: str) -> bool:
    words = re.split(r"[\s/-]+", (ptype or "").strip().upper())
    return bool(words) and words[0] != "OWNER" and words[-1] in NY_ENTITY_TYPE_WORDS


def _iso(mdy: str) -> str:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", mdy or "")
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else (mdy or "")


def fetch():
    as_of = ""
    try:
        page = get(SHORTLIST_URL).text
        m = re.search(r"Data was last updated:\s*(\d{1,2}/\d{1,2}/\d{4})", page)
        as_of = _iso(m.group(1)) if m else ""
    except Exception:
        pass
    rows = xlsx_rows(get(FILE_URL).content)
    if not rows or "provider_name" not in rows[0]:
        raise SystemExit(f"{SOURCE}: unexpected file layout: {list(rows[0]) if rows else 'empty'}")
    out = []
    for r in rows:
        ptype = r.get("provider_type", "")
        base = {"license": r.get("license_num", ""), "npi": r.get("npi_num", ""), "state": "NY",
                "excl_type": "Medicaid exclusion",
                "excl_date": _iso(r.get("exclusion_effective_date", "")),
                "provider_type": ptype}
        out.extend(name_rows(r.get("provider_name", ""), _ny_entity_type(ptype), base))
    return as_of, out
