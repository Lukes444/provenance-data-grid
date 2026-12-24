"""Indiana: IHCP Provider Terminations "for cause" (FSSA OMPP, XLSX). Informational only.

The page links one XLSX ("Terminated providers"); its title row says
"Provider Terminations (As of <Month YYYY>)", which is list_as_of. FSSA says
on the page: "This list reflects historical and current 'for cause'
terminations. This list is not an active or ongoing exclusionary list. It is
intended solely for informational purposes." Re-enrolled providers are listed
separately, in a PDF, which is not read. So every row's excl_type says it is
not an exclusion, and screening reports these as informational matches that
never flag (as with Medicare opt-out).

Names are one string as published ("Abubakar Durrani, MD"); cells with several
NPIs give one row per NPI; the service locations go to detail.
"""

import re
from datetime import datetime
from urllib.parse import urljoin

from exclusion_sources._common import get, xlsx_rows

SOURCE = "state_in"
SOURCE_NAME = "Indiana Medicaid Provider Terminations (for cause)"
URL = ("https://www.in.gov/fssa/ompp/provider-information/"
       "termination-of-provider-participation-in-medicaid-and-chip")
JURISDICTION = "IN"

_LINK = re.compile(r'href="([^"]*OMPP_Terminations[^"]*\.xlsx)"', re.I)
_AS_OF = re.compile(r"As of\s+([A-Za-z]+)\s+(\d{4})", re.I)
EXCL_TYPE = "For-cause termination (FSSA: historical list, not an exclusion list)"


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


def fetch():
    page = get(URL).text
    m = _LINK.search(page)
    if not m:
        raise RuntimeError("IN: terminations file link not found on the official page")
    r = get(urljoin(URL, m.group(1)))

    import io
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True).worksheets[0]
    title = _clean(next(ws.iter_rows(max_row=1, values_only=True))[0])
    hit = _AS_OF.search(title)
    as_of = f"{hit.group(1).title()} {hit.group(2)}" if hit else ""

    out = []
    for row in xlsx_rows(r.content):
        name = _clean(row.get("Provider Name"))
        if not name:
            continue
        ident = _clean(row.get("National Provider Identification (NPI)"))
        npis = [n for n in re.findall(r"\d+", ident) if len(n) == 10] or [""]
        locations = "; ".join(_clean(x) for x in str(row.get("Service Location Address") or "").splitlines()
                              if _clean(x))
        date_col = next((k for k in row if k and k.strip().startswith("Termination Effective")), "")
        for npi in npis:
            out.append({
                "name": name,
                "npi": npi,
                "state": "IN",
                "excl_type": EXCL_TYPE,
                "excl_date": _iso(row.get(date_col)),
                "service_locations": locations,
            })
    return (as_of or r.headers.get("last-modified", "")), out
