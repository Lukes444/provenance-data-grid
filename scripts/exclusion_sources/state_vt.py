"""Vermont: Vermont Medicaid Excluded Providers List (DVHA, monthly XLSX).

DVHA's page "Medicaid Excluded Providers" links the "State Excluded Provider
List" on vtmedicaid.com (Gainwell runs the portal for DVHA); that page links
one XLSX at a fixed path. Its title row reads "Vermont Monthly List of For
Cause Exclusions - <Month YYYY>"; list_as_of is that month plus the file's
Last-Modified date.

DVHA: the list holds providers excluded "for cause" by DVHA and the Agency of
Human Services, and "may or may not include providers excluded as a result of
action taken by other federal or state entities".

Columns (by position; the file has two columns headed "State", the second is
a numeric reason code): VT Medicaid Provider ID, NPI, Provider Full Name
("LAST,FIRST M [credential]" for people, organizations as named), Provider
Type, City, State, reason code, Reason, Effective Date, End Date (12/31/2382
means open-ended), Reinstatement Date. The file's key says a reinstatement
date means the exclusion has ended, so those rows are dropped. The rows end at
the first blank name; notes and the key follow.
"""

import io
import re
from datetime import datetime

from exclusion_sources._common import get, person_name
from exclusion_sources.state_ny import is_entity

SOURCE = "state_vt"
SOURCE_NAME = "Vermont Medicaid Excluded Providers List"
URL = "https://dvha.vermont.gov/providers/medicaid-excluded-providers"
JURISDICTION = "VT"

FILE_URL = "https://www.vtmedicaid.com/assets/provEnroll/excludedProvidersList/ExcludedProvidersList.xlsx"
HEADER = ["VT Medicaid Provider ID", "Provider NPI", "Provider Full Name", "Provider Type", "Provider City",
          "State", "State", 'Reason or "Cause" for Exclusion', "Provider Exclusion Status Effective Date",
          "Provider Exclusion Status End Date", "Reinstatement Date with Vermont Medicaid if Applicable"]
_TITLE = re.compile(r"For Cause Exclusions\s*-\s*([A-Za-z]+ \d{4})", re.I)
OPEN_ENDED_YEAR = 2300
# Credentials and titles written after the given names ("LAUREN A LCMHC", "DONALD E PSY D").
CREDENTIALS = {"MD", "DO", "DDS", "DMD", "PHD", "PSY", "PSYD", "NP", "PA", "RN", "LPN", "APRN", "LICSW",
               "LCSW", "LCMHC", "LMHC", "LADC", "MA", "MS", "MSW", "MDDPH", "MPH", "DPH", "BSLM", "DC",
               "OD", "PT", "OT", "CNA", "MR", "MRS", "DR"}
SUFFIXES = {"JR", "SR", "II", "III", "IV"}


def _split_vt(listed: str) -> tuple[str, str, str, str]:
    """'LAST,FIRST [M] [JR] [CREDENTIALS]' -> (first, middle, last, credential)."""
    last, _, given = listed.partition(",")
    toks = [t.strip(".") for t in given.split() if t.strip(".")]
    first = toks[0] if toks else ""
    middle, suffix, cred = [], [], []
    for t in toks[1:]:
        if t in SUFFIXES:
            suffix.append(t)
        elif t in CREDENTIALS or (cred and len(t) == 1):
            cred.append(t)
        else:
            middle.append(t)
    return first, " ".join(middle), " ".join(last.split() + suffix), " ".join(cred)


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    v = _clean(v)
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def fetch():
    r = get(FILE_URL)
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True).worksheets[0]
    raw = [list(row) for row in ws.iter_rows(values_only=True)]
    month = ""
    hdr_i = None
    for i, row in enumerate(raw[:10]):
        cells = [_clean(c) for c in row]
        for c in cells:
            m = _TITLE.search(c)
            if m:
                month = m.group(1)
        if cells[:3] == HEADER[:3]:
            hdr_i = i
            break
    if hdr_i is None or [_clean(c) for c in raw[hdr_i][:len(HEADER)]] != HEADER:
        raise SystemExit(f"{SOURCE}: unexpected file layout: {raw[hdr_i] if hdr_i is not None else raw[:3]}")
    posted = r.headers.get("last-modified", "")
    try:
        posted = datetime.strptime(posted, "%a, %d %b %Y %H:%M:%S %Z").date().isoformat()
    except ValueError:
        pass
    as_of = f"{month} list, posted {posted}" if month else posted

    out = []
    for row in raw[hdr_i + 1:]:
        row = row + [None] * max(0, len(HEADER) - len(row))
        c = [_clean(x) for x in row[:len(HEADER)]]
        name = c[2]
        if not name:
            break  # end of the rows; notes and the key follow
        if _date(row[10]) or c[10]:
            continue  # reinstated: the exclusion has ended
        npi = re.sub(r"\D", "", c[1])
        eff, end = _date(row[8]), _date(row[9])
        base = {"ext_id": c[0], "npi": npi if len(npi) == 10 else "", "state": c[5] or "VT",
                "excl_type": c[7], "excl_date": eff.isoformat() if eff else c[8],
                "provider_type": c[3], "city": c[4], "reason_code": c[6],
                "exclusion_end": end.isoformat() if end and end.year < OPEN_ENDED_YEAR else "",
                "listed_name": name}
        if "," in name and not is_entity(name):
            first, middle, last, cred = _split_vt(name)
            rec = {"name": person_name(first, middle, last) or name, "first": first, "middle": middle,
                   "last": last}
            if cred:
                rec["credential"] = cred
        else:
            rec = {"name": name, "business": name}
        out.append({**base, **rec})
    return as_of, out
