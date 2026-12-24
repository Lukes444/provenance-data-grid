"""Pennsylvania DHS: Medicheck (precluded providers) list, "Download Text File" (CSV, daily).

The file keeps providers whose preclusion has ended. DHS says that when the
end date has passed, the provider is no longer excluded as of that date; those
rows and rows with Status "Reinstated" are left out.
"""

import re
from datetime import date

from exclusion_sources._common import csv_rows, get, person_name

SOURCE = "state_pa"
SOURCE_NAME = "Pennsylvania DHS Medicheck Precluded Provider List"
URL = "https://www.humanservices.dhs.pa.gov/Medchk/"
JURISDICTION = "PA"

FILE_URL = "https://www.humanservices.dhs.pa.gov/Medchk/MedchkSearch/Medchk?target=_blank"


def _iso(mdy: str) -> str:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", (mdy or "").strip())
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else ""


def fetch():
    raw = get(FILE_URL).content
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    rows = csv_rows(text)
    if not rows or "NAM_LAST_PROVR" not in rows[0] or "EndDate" not in rows[0]:
        raise SystemExit(f"{SOURCE}: unexpected file layout: {list(rows[0]) if rows else 'empty'}")
    today = date.today().isoformat()
    out, latest = [], ""
    for r in rows:
        r = {k: (v or "").strip() for k, v in r.items() if k}
        changed = _iso(r.get("DTE_CHANGE_LAST")) or _iso(r.get("ListDate"))
        latest = max(latest, changed)
        end = _iso(r.get("EndDate"))
        status = r.get("Status", "")
        if status.lower() == "reinstated" or (end and end <= today):
            continue
        last, first, middle = r.get("NAM_LAST_PROVR", ""), r.get("NAM_FIRST_PROVR", ""), r.get("NAM_MIDDLE_PROVR", "")
        business = r.get("NAM_BUSNS_MP", "")
        oos = re.match(r"Out of State \(([A-Z]{2})\)", r.get("CAO", ""))
        row = {"npi": r.get("IDN_NPI", ""), "license": r.get("LicenseNumber", ""),
               "state": oos.group(1) if oos else "PA",
               "excl_type": status or "Precluded", "excl_date": _iso(r.get("BeginDate")),
               "end_date": end, "listed_name": r.get("ProviderName", ""),
               "county_office": r.get("CAO", ""), "alt_name": r.get("NAM_PROVR_ALT", "")}
        if last:
            row.update(name=person_name(first, middle, last), first=first, middle=middle, last=last)
            if r.get("NAM_SUFFIX_PROVR"):
                row["name"] += " " + r["NAM_SUFFIX_PROVR"]
            if r.get("NAM_TITLE_PROVR"):
                row["title"] = r["NAM_TITLE_PROVR"]
            if business:
                row["affiliation"] = business
        elif business or r.get("ProviderName"):
            row.update(name=business or r["ProviderName"], business=business or r["ProviderName"])
        else:
            continue
        out.append(row)
        # The listed alternate name ("Kempton, James Earl") gets its own row so it can be found.
        alt = row.get("alt_name", "")
        if alt and last:
            a_last, _, a_rest = re.sub(r"\([^)]*\)", " ", alt).partition(",")
            alt_name = " ".join((a_rest.strip() + " " + a_last.strip()).split()) if a_rest else alt
            if re.sub(r"[^A-Z]", "", alt_name.upper()) != re.sub(r"[^A-Z]", "", row["name"].upper()):
                out.append({**{k: v for k, v in row.items() if k not in ("first", "middle", "last", "alt_name")},
                            "name": alt_name, "alias_of": row["name"]})
    return (f"latest change {latest}" if latest else ""), out
