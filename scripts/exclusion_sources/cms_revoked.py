"""CMS: Revoked Medicare providers and suppliers (data.cms.gov, quarterly)."""

from exclusion_sources._common import get, person_name

SOURCE = "cms_revoked"
SOURCE_NAME = "CMS Revoked Medicare Providers and Suppliers"
URL = "https://data.cms.gov/data-api/v1/dataset/a6496a7d-4e19-479a-a9ad-d4c0a49e07c3/data"
JURISDICTION = "US federal"


def fetch():
    rows, offset = [], 0
    while True:
        page = get(URL, params={"size": 5000, "offset": offset}).json()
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
