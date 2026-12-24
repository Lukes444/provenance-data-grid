"""Maryland: Maryland Medicaid Sanctioned Provider List (MDH, monthly XLSX).

The file ends with a legend of SANCTION TYPE codes ("LB = Licensing Board
discipline ..."); it is read from the file and used to spell out each code
(combined codes such as MFVVU-A or LB/HHS are spelled out part by part; codes
the legend lacks, such as OIG or LC, stay as published). The page says that
for type LB the provider's license status should be verified with the
Maryland licensing board.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, person_name, xlsx_rows

SOURCE = "state_md"
SOURCE_NAME = "Maryland Medicaid Sanctioned Provider List"
URL = "https://health.maryland.gov/mmcp/provider/Pages/sanctioned_list.aspx"
JURISDICTION = "MD"

_LINK = re.compile(r'href="([^"]*sanctioned-list/[^"]*\.xlsx)"', re.I)
_AS_OF = re.compile(r"Sanctioned Provider List\W*as of\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)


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


_LEGEND = re.compile(r"^([A-Z]{1,6})\s*=\s*(.+)$")


def _spell(code: str, legend: dict) -> str:
    parts = [p for p in re.split(r"[-/]", code) if p]
    if not parts or not any(p.upper() in legend for p in parts):
        return code
    return code + " (" + "; ".join(legend.get(p.upper(), p) for p in parts) + ")"


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("MD: download link not found on the official page")
    r = get(urljoin(URL, m.group(1)))
    text = re.sub(r"<[^>]+>|&#160;|[​\xa0]", " ", page)
    hit = _AS_OF.search(re.sub(r"\s+", " ", text))
    as_of = datetime.strptime(hit.group(1), "%m/%d/%Y").date().isoformat() if hit else ""
    rows = xlsx_rows(r.content)
    legend = {}
    for row in rows:
        m = _LEGEND.match(_clean(row.get("LAST NAME/ORGANIZATION")))
        if m and not any(_clean(v) for k, v in row.items() if k != "LAST NAME/ORGANIZATION"):
            legend[m.group(1).upper()] = m.group(2)
    out = []
    for row in rows:
        last_or_org = _clean(row.get("LAST NAME/ORGANIZATION"))
        first = _clean(row.get("FIRST NAME"))
        if not last_or_org or not any(_clean(v) for k, v in row.items() if k != "LAST NAME/ORGANIZATION"):
            continue  # legend lines and the trailing date line
        code = _clean(row.get("SANCTION TYPE"))
        kind = _clean(row.get("TYPE OF ENTITY/PROFESSION"))
        is_person = bool(first)
        npi = re.sub(r"\D", "", _clean(row.get("NPI")))
        csz = _clean(row.get("CITY/STATE/ZIP"))
        st = re.search(r"\b([A-Z]{2})\.?,?\s+\d{5}", csz.upper())
        out.append({
            "name": person_name(first, "", last_or_org) if is_person else last_or_org,
            "first": first if is_person else "",
            "last": last_or_org if is_person else "",
            "business": "" if is_person else last_or_org,
            "npi": npi if len(npi) == 10 else "",
            "license": _clean(row.get("LICENSE NO")),
            "state": st.group(1) if st else "MD",
            "excl_type": _spell(code, legend),
            "excl_date": _iso(row.get("TERMINATION/SANCTION DATE")),
            "provider_type": kind,
            "city_state_zip": csz,
        })
    return (as_of or r.headers.get("last-modified", "")), out
