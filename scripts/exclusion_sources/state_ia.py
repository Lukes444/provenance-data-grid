"""Iowa: Iowa Medicaid Sanctions List (Iowa HHS, monthly XLSX).

The page links one XLSX ("Iowa Medicaid Sanctions List"); the file is named
for the month it covers ("..._November_2026_...") and its sheet carries the
month too. Neither gives a day, so list_as_of is that month plus the date the
file was posted (Last-Modified).

One row per sanction: a provider can appear more than once (e.g. a state
participation suspension and a federal exclusion). Rows whose "Sanction End
Date" has passed (a date, or "N Years" after the effective date) are dropped:
the sanction is over. "Indefinite" and "Federal Authority" (the federal
exclusion governs) stay. The NPI column also holds Iowa Medicaid IDs
("X000..."); those go to detail.
"""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_ia"
SOURCE_NAME = "Iowa Medicaid Sanctions List"
URL = "https://hhs.iowa.gov/medicaid/provider-services/excluded-individuals-and-entities"
JURISDICTION = "IA"

# The link's aria-label names the file; the href is a Drupal media download.
_LINK = re.compile(r'href="(/media/\d+/download[^"]*)"[^>]*aria-label="\s*Iowa Medicaid Sanctions List', re.I)
_MONTH = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                    r"[ _]+(\d{4})", re.I)
_NA = {"", "N/A", "NA", "NONE"}


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _na(v) -> str:
    v = _clean(v)
    return "" if v.upper() in _NA else v


def _date(v: str) -> date | None:
    v = _clean(v)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def _iso(v: str) -> str:
    d = _date(v)
    return d.isoformat() if d else _na(v)


def _end(eff: date | None, end: str) -> date | None:
    """The sanction's end date, if the file gives one."""
    d = _date(end)
    if d:
        return d
    m = re.fullmatch(r"(\d+)\s*years?", _clean(end), re.I)
    if m and eff:
        try:
            return eff.replace(year=eff.year + int(m.group(1)))
        except ValueError:  # Feb 29
            return eff.replace(year=eff.year + int(m.group(1)), day=28)
    return None


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("IA: sanctions list link not found on the official page")
    r = get(urljoin(URL, m.group(1).replace("&amp;", "&")))
    fname = re.search(r'filename="?([^";]+)', r.headers.get("content-disposition", ""))
    month = _MONTH.search(fname.group(1) if fname else "")
    posted = r.headers.get("last-modified", "")
    try:
        posted = datetime.strptime(posted, "%a, %d %b %Y %H:%M:%S %Z").date().isoformat()
    except ValueError:
        pass
    as_of = (f"{month.group(1).title()} {month.group(2)} list, posted {posted}" if month else posted)

    today = date.today()
    out = []
    for row in xlsx_rows(r.content):
        last = _na(row.get("Last Name"))
        given = _na(row.get("First Name")).split()
        biz = _na(row.get("Legal Business Name"))
        if not (last or biz):
            continue
        eff = _date(row.get("Effective Date"))
        end_raw = _clean(row.get("Sanction End Date"))
        end = _end(eff, end_raw)
        if end and end < today:
            continue  # sanction over
        ident = _clean(row.get("NPI"))
        npi = ident if re.fullmatch(r"\d{10}", ident) else ""
        if last:
            rec = {"name": person_name(given[0] if given else "", " ".join(given[1:]), last),
                   "first": given[0] if given else "", "middle": " ".join(given[1:]), "last": last,
                   "business": biz}
        else:
            rec = {"name": biz, "business": biz}
        lic_type, lic_no = _na(row.get("State License Type")), _na(row.get("State License Number"))
        out.append({
            **rec,
            "npi": npi,
            "license": " ".join(x for x in (lic_type, lic_no) if x) if lic_no else "",
            "state": "IA",
            "excl_type": _clean(row.get("Type of Sanction")),
            "excl_date": eff.isoformat() if eff else "",
            "sanction_end": end.isoformat() if end else end_raw,
            "eligible_to_reapply": _iso(row.get("Eligible to Reapply Date")),
            "authority": _clean(row.get("Authority")),
            "specialty": _na(row.get("Specialty")),
            "ia_medicaid_id": "" if npi else _na(ident),
            "affiliated_npi": _na(row.get("Affiliated NPI")),
        })
    return as_of, out
