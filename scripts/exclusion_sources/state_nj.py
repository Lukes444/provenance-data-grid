"""New Jersey: Treasury "Medical" debarment list (NJ Medicaid Ineligible Provider List).

New Jersey's consolidated debarment list (Division of Revenue and Enterprise
Services) has five categories; only the MEDICAL category is loaded. Its search
page describes it as the Ineligible Provider List: entities and individuals
excluded from NJ Medicaid by disqualification, suspension, debarment or
termination. Almost all rows come from the Department of Human Services,
Medical Assistance (Medicaid) agency (dept 54, agency 7540).

File: tab-delimited TXT linked from the search page, 22 documented columns.
Rows whose Expiration Date has passed are left out; text values such as
PERMANENT, RETIRED or DECEASED are kept in detail. A row naming both a firm and
an individual becomes two rows (the individual, and the firm once), both with
the row's NPI, since the file does not say whose NPI it is.
"""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name

SOURCE = "state_nj"
SOURCE_NAME = "New Jersey Medicaid Ineligible Provider List (Treasury debarment list, Medical category)"
URL = "https://www.nj.gov/treasury/revenue/debarment/debarsearch-medical.shtml"
JURISDICTION = "NJ"

_LINK = re.compile(r'href="([^"]*/Debarment-MEDICAL\.txt)"', re.I)
_UPDATED = re.compile(r"Search data last updated on:\s*\w+,\s*(\d{1,2}/\d{1,2}/\d{2})", re.I)
_COLS = ("firm", "individual", "vendor_id", "firm_street", "firm_city", "firm_state", "firm_zip",
         "firm_plus4", "npi", "ind_street", "ind_city", "ind_state", "ind_zip", "ind_plus4",
         "category", "action", "reason", "dept", "agency", "effective", "expiration", "permanent")
_REASON = {"A": "Criminal Offense", "B": "Organized Crime Contract", "C": "Antitrust / Anti-Kickback",
           "D": "Election Law Offense", "E": "Discrimination Law", "F": "Wage & Hour Violation",
           "G": "Industry Law Violation", "H": "Failure To Perform", "I": "Poor Performance",
           "J": "Contingent Fees", "K": "Other"}


_TITLES = {"VP", "PRES", "PRESIDENT", "CEO", "CFO", "COO", "OWNER", "DIRECTOR", "MGR", "MANAGER"}


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def _date(v: str):
    try:
        return datetime.strptime(_clean(v), "%m/%d/%Y").date()
    except ValueError:
        return None


def _records(text: str) -> list[dict]:
    """Parse the file; a few names contain a line break, so join short lines."""
    recs, buf = [], ""
    for line in text.splitlines():
        buf = f"{buf} {line}" if buf else line
        if buf.count("\t") >= len(_COLS) - 1:
            recs.append(dict(zip(_COLS, buf.split("\t"))))
            buf = ""
    return recs


def _person(raw: str) -> dict:
    """'LAST, FIRST M. (CRED)' -> parts; the credential goes to detail."""
    cred = " ".join(re.findall(r"\(([^)]*)\)", raw))
    raw = _clean(re.sub(r"\([^)]*\)", " ", raw))
    if "," in raw:
        last, rest = (x.strip() for x in raw.split(",", 1))
        if rest.upper().strip(".") in _TITLES:  # "Agostino Ducato, VP": a title, not a first name
            cred = " ".join(x for x in (cred, rest) if x)
            toks = last.split()
            last, rest = (toks[-1], " ".join(toks[:-1])) if len(toks) > 1 else (last, "")
    else:
        last, rest = raw, ""
    toks = rest.split()
    first, middle = (toks[0] if toks else ""), " ".join(toks[1:])
    return {"name": person_name(first, middle, last), "first": first, "middle": middle,
            "last": last, "credential": cred}


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("NJ: Debarment-MEDICAL.txt link not found on the official page")
    r = get(urljoin(URL, m.group(1)))
    hit = _UPDATED.search(re.sub(r"<[^>]+>", " ", page))
    as_of = datetime.strptime(hit.group(1), "%m/%d/%y").date().isoformat() if hit else ""
    today = date.today()
    out, firms_seen, expired = [], set(), 0
    for rec in _records(r.content.decode("latin-1")):
        rec = {k: _clean(v) for k, v in rec.items()}
        if rec["category"] and rec["category"] != "MEDICAL":
            continue
        exp = _date(rec["expiration"])
        if exp and exp < today:
            expired += 1
            continue
        eff = _date(rec["effective"])
        npi = re.sub(r"\D", "", rec["npi"])
        common = {
            "npi": npi if len(npi) == 10 else "",
            "excl_type": rec["action"].title(),
            "excl_date": eff.isoformat() if eff else "",
            "reason": _REASON.get(rec["reason"], rec["reason"]),
            "expiration": exp.isoformat() if exp else rec["expiration"].title(),  # kept so matching can see it pass
            "permanent": {"Y": "yes", "N": "no"}.get(rec["permanent"], ""),
            "agency_code": rec["agency"],
        }
        if rec["individual"]:
            p = _person(rec["individual"])
            out.append({**p, **common, "state": rec["ind_state"] or rec["firm_state"] or "NJ",
                        "firm": rec["firm"], "city": rec["ind_city"]})
        if rec["firm"]:
            key = (rec["firm"].upper(), common["excl_date"], rec["action"])
            if key in firms_seen:
                continue
            firms_seen.add(key)
            out.append({"name": rec["firm"], "business": rec["firm"], **common,
                        "state": rec["firm_state"] or "NJ", "city": rec["firm_city"]})
    return as_of or r.headers.get("last-modified", ""), out
