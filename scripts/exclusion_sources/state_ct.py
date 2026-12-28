"""Connecticut: DSS Quality Assurance Administrative Actions List (Department of Social
Services; HTML table).

The DSS page "Quality Assurance Administrative Actions List" shows the list in
an iframe served by portaldir.ct.gov (actiondb.asp): one plain HTML table, no
login or CAPTCHA. Columns: Name ("Last, First M"; blank, shown as ",", when
the action is against a business), Business, Specialty, Address, Effective
Date, Period ("5 years", "Indefinite"), Administrative Action (Suspension,
Exclusion, Termination). DSS calls these vendors "that have had a decision
against them for not complying with DSS regulations". The table carries no
date, so list_as_of is the fetch date.

A row with both a person and a business gives one row for the person, with
the business in `business` (both are matched). A few rows are test entries
left in the table (no name, no business, action "t" / "Test a11y"); they are
skipped. Reinstatement is not automatic after a suspension or termination
period (Regs. Conn. State Agencies 17-83k-7: the vendor must request it), so
every listed row is kept and the computed period end goes to detail.
"""

import html as htmllib
import re
from datetime import date, datetime

from exclusion_sources._common import get, person_name

SOURCE = "state_ct"
SOURCE_NAME = "Connecticut DSS Administrative Actions List"
URL = "https://portal.ct.gov/DSS/Quality-Assurance/Quality-Assurance-Administrative-Actions-List"
JURISDICTION = "CT"

TABLE_URL = "https://portaldir.ct.gov/dss/ASPApps/list/actiondb.asp"
HEADER = ["Name", "Business", "Specialty", "Address", "Effective Date", "Period", "Administrative Action"]
# Published spellings, typos included, -> action.
ACTIONS = {"suspension": "suspension", "exclusion": "exclusion", "exlcusion": "exclusion",
           "termination": "termination"}
_PAREN = re.compile(r"^(.*?)\s*\(([^)]+)\)\s*$")
_AKA = re.compile(r"\s+(?:a/?k/?a|a/ka)\.?\s+", re.I)
_TR = re.compile(r"(?is)<tr\b.*?</tr>")
_CELL = re.compile(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>")


def _clean(v) -> str:
    v = htmllib.unescape(re.sub(r"<[^>]+>", " ", v or ""))
    return re.sub(r"\s+", " ", v.replace("\xa0", " ")).strip()


def _date(v: str) -> date | None:
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def _period_end(eff: date | None, period: str) -> str:
    m = re.fullmatch(r"(\d+)\s*years?", period, re.I)
    if not (m and eff):
        return ""
    try:
        return eff.replace(year=eff.year + int(m.group(1))).isoformat()
    except ValueError:  # Feb 29
        return eff.replace(year=eff.year + int(m.group(1)), day=28).isoformat()


def fetch():
    r = get(TABLE_URL)
    text = r.content.decode(r.encoding or "latin-1", errors="replace")
    trs = _TR.findall(text)
    if not trs or [_clean(c) for c in _CELL.findall(trs[0])] != HEADER:
        raise SystemExit(f"{SOURCE}: unexpected table layout: {[_clean(c) for c in _CELL.findall(trs[0])] if trs else 'no rows'}")
    out = []
    for tr in trs[1:]:
        cells = [_clean(c) for c in _CELL.findall(tr)]
        if len(cells) != len(HEADER):
            continue
        listed, biz, spec, addr, eff_s, period, action = cells
        listed = listed.strip(" ,")
        if not listed and not biz:
            continue  # test rows
        kind = ACTIONS.get(action.lower())
        eff = _date(eff_s)
        base = {"state": "CT", "excl_type": f"DSS {kind}" if kind else f"DSS administrative action: {action}",
                "action_as_published": action,
                "excl_date": eff.isoformat() if eff else eff_s, "period": period,
                "period_end": _period_end(eff, period), "specialty": spec, "address": addr}
        biz = "" if biz.upper() in ("N/A", "NA") else biz
        spec = "" if spec.upper() in ("N/A", "NA") else spec
        base["specialty"] = spec
        if not listed:
            out.append({**base, "name": biz, "business": biz})
            continue
        # "Last, First M". Other surnames are given as "Balkas (Steiner)" or
        # "Rosario a/ka. Connors"; each becomes an extra row with alias_of.
        surname, _, given = listed.partition(",")
        given_t = [t.strip(".") for t in given.split() if t.strip(".")]
        first, middle = (given_t[0], " ".join(given_t[1:])) if given_t else ("", "")
        m = _PAREN.match(surname)
        if m:
            surnames = [m.group(1), m.group(2)]
        else:
            surnames = [x for x in _AKA.split(surname) if x.strip()]
        surnames = [" ".join(x.split()) for x in surnames]
        primary = person_name(first, middle, surnames[0]) or listed
        for i, last in enumerate(surnames):
            rec = {"name": person_name(first, middle, last), "first": first, "middle": middle,
                   "last": last, "business": biz, "listed_name": listed}
            if i:
                rec["alias_of"] = primary
            out.append({**base, **rec})
    return date.today().isoformat(), out
