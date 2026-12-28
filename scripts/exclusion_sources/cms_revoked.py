"""CMS: Revoked Medicare providers and suppliers (data.cms.gov, quarterly).

CMS publishes each quarterly release under a new dataset id; the current one is
the API distribution marked "latest" in https://data.cms.gov/data.json. A
hardcoded id would silently stay on an old release.
"""

from exclusion_sources._common import get, person_name

SOURCE = "cms_revoked"
SOURCE_NAME = "CMS Revoked Medicare Providers and Suppliers"
URL = "https://data.cms.gov/provider-characteristics/medicare-provider-supplier-enrollment/revoked-medicare-providers-and-suppliers"
JURISDICTION = "US federal"

CATALOG = "https://data.cms.gov/data.json"
# Jul-Sep 2026 release (the "latest" one on Dec 27, 2026); used only if the catalog can't be read.
FALLBACK_API = "https://data.cms.gov/data-api/v1/dataset/a6496a7d-4e19-479a-a9ad-d4c0a49e07c3/data"


def _current_api() -> str:
    """The API URL of the newest Revoked Medicare Providers and Suppliers release."""
    try:
        catalog = get(CATALOG).json()
    except Exception:
        return FALLBACK_API
    best = None  # (period end, is_latest, url)
    for ds in catalog.get("dataset", []):
        if not ds.get("title", "").lower().startswith("revoked medicare providers and suppliers"):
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
        page = get(api, params={"size": 5000, "offset": offset}).json()
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        if len(page) < 5000:
            break
    out = []
    for r in rows:
        first, last, org = r.get("FIRST_NAME", ""), r.get("LAST_NAME", ""), r.get("ORG_NAME", "")
        out.append({
            "name": org or person_name(first, r.get("MDL_NAME", ""), last),
            "first": first, "last": last, "business": org,
            "npi": r.get("NPI", ""), "state": r.get("STATE_CD", "") or r.get("STATE", ""),
            "excl_type": r.get("REVOCATION_RSN", "") or r.get("REVOCATION_REASON", ""),
            "excl_date": r.get("REVOCATION_EFCTV_DT", "") or r.get("REVOCATION_EFFECTIVE_DATE", ""),
            "reenrollment_bar_expires": r.get("REENROLLMENT_BAR_EXPRTN_DT", ""),
            "provider_type": r.get("PROVIDER_TYPE_DESC", ""),
        })
    as_of = max((o["excl_date"] for o in out if o["excl_date"]), default="")
    return (f"latest revocation {as_of}" if as_of else ""), out
