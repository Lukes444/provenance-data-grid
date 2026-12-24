"""CMS: Medicare Opt-Out Affidavits (data.cms.gov, monthly).

Practitioners who opted out of Medicare and contract privately with Medicare
patients. Opting out is NOT an exclusion or a sanction; rows are labelled so.
Each month CMS publishes a new dataset id; the current one is the API
distribution marked "latest" in https://data.cms.gov/data.json.
"""

from exclusion_sources._common import get, person_name

SOURCE = "cms_optout"
SOURCE_NAME = "CMS Medicare Opt-Out Affidavits"
URL = "https://data.cms.gov/provider-characteristics/medicare-provider-supplier-enrollment/opt-out-affidavits"
JURISDICTION = "US federal"

CATALOG = "https://data.cms.gov/data.json"
FALLBACK_API = "https://data.cms.gov/data-api/v1/dataset/9887a515-7552-4693-bf58-735c77af46d7/data"
PAGE = 5000


def _current_api() -> str:
    """The API URL of the newest Opt Out Affidavits dataset in the CMS catalog."""
    try:
        catalog = get(CATALOG).json()
    except Exception:
        return FALLBACK_API
    best = None  # (period end, is_latest, url)
    for ds in catalog.get("dataset", []):
        if not ds.get("title", "").lower().startswith("opt out affidavits"):
            continue
        for d in ds.get("distribution", []):
            url = d.get("accessURL") or ""
            if d.get("format") != "API" or "/data-api/" not in url:
                continue
            end = ""
            for t in d.get("temporal") or ds.get("temporal") or []:
                if isinstance(t, dict):
                    end = max(end, t.get("endDate", ""))
            key = (end, d.get("description") == "latest", url)
            if best is None or key > best:
                best = key
    return best[2] if best else FALLBACK_API


def fetch():
    api = _current_api()
    rows, offset = [], 0
    while True:
        page = get(api, params={"size": PAGE, "offset": offset}).json()
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        if len(page) < PAGE:
            break
    out = []
    for r in rows:
        first, last = r.get("First Name", ""), r.get("Last Name", "")
        out.append({
            "name": person_name(first, "", last),
            "first": first, "last": last,
            "npi": r.get("NPI", ""), "state": r.get("State Code", ""),
            "excl_type": "Medicare opt-out (not an exclusion)",
            "excl_date": r.get("Optout Effective Date", ""),
            "optout_end_date": r.get("Optout End Date", ""),
            "specialty": r.get("Specialty", ""),
            "city": r.get("City Name", ""),
            "eligible_to_order_and_refer": r.get("Eligible to Order and Refer", ""),
        })
    as_of = max((r.get("Last Updated", "") for r in rows), default="")
    return (f"CMS last updated {as_of}" if as_of else ""), out
