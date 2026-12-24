"""SAM.gov Exclusions public extract (GSA, daily).

Downloads SAM_Exclusions_Public_Extract_V2_YYDDD.ZIP from the SAM.gov Entity/
Exclusions Extracts API (https://open.gsa.gov/api/sam-entity-extracts-api/).
The daily file appears after about 7 AM ET, so the newest likely date is
tried first, then earlier days.

The personal API key allows 10 requests a day: this makes at most
MAX_ATTEMPTS downloads per run, steps back a day only when the file is not
there, and stops on any other error. The key is never printed: errors are
reported without the request URL.

Only active records are kept (Record Status / Termination Date). D&B-sourced
fields are dropped; the UEI is kept when present.
"""

import csv
import io
import re
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.config import settings  # noqa: E402
from exclusion_sources._common import UA, person_name  # noqa: E402

SOURCE = "sam"
SOURCE_NAME = "SAM.gov Exclusions"
URL = "https://sam.gov/data-services/Exclusions/Public%20V2?privacy=Public"
JURISDICTION = "US federal"

API = "https://api.sam.gov/data-services/v1/extracts"
MAX_ATTEMPTS = 3


def _file_name(d) -> str:
    return f"SAM_Exclusions_Public_Extract_V2_{d:%y}{d.timetuple().tm_yday:03d}.ZIP"


def _redact(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def _download() -> tuple[str, bytes]:
    key = settings.sam_gov_api_key
    if not key:
        raise RuntimeError("SAM_GOV_API_KEY is not set; the SAM.gov key needs renewal or configuration")
    now = datetime.now(ZoneInfo("America/New_York"))
    day = now.date() if now.hour >= 8 else now.date() - timedelta(days=1)
    tried = []
    for _ in range(MAX_ATTEMPTS):
        name = _file_name(day)
        tried.append(name)
        try:
            r = httpx.get(API, params={"api_key": key, "fileName": name}, timeout=300,
                          follow_redirects=True, headers={"User-Agent": UA})
        except httpx.HTTPError as e:
            raise RuntimeError(f"SAM.gov download of {name} failed: {type(e).__name__}: "
                               f"{_redact(str(e), key)}") from None
        body = r.content
        if r.status_code == 200 and body[:2] == b"PK":
            return day.isoformat(), body
        msg = _redact(body[:300].decode("utf-8", "replace"), key)
        if r.status_code in (401, 403) or "API_KEY" in msg.upper():
            raise RuntimeError(f"SAM.gov rejected the API key (HTTP {r.status_code}): the SAM key "
                               f"needs renewal at sam.gov (Workspace > Profile > Public API Key). {msg}")
        if r.status_code == 429:
            raise RuntimeError(f"SAM.gov daily request limit reached (HTTP 429); try tomorrow. {msg}")
        if r.status_code in (400, 404) or (r.status_code == 200 and body[:2] != b"PK"):
            # file not published for that day; try the day before
            day -= timedelta(days=1)
            continue
        raise RuntimeError(f"SAM.gov download of {name} failed: HTTP {r.status_code}: {msg}")
    raise RuntimeError(f"SAM.gov extract not found; tried {', '.join(tried)}")


def _parse(content: bytes) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        text = z.read(name).decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(text)))


def _g(r: dict, *keys: str) -> str:
    for k in keys:
        v = r.get(k)
        if v and v.strip():
            return v.strip()
    return ""


def _iso(d: str) -> str:
    """YYYY-MM-DD (the V2 extract's format) or MM/DD/YYYY, as YYYY-MM-DD."""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(d, fmt).date().isoformat()
        except ValueError:
            pass
    return d


def _active(r: dict, today: str) -> bool:
    status = _g(r, "Record Status").lower()
    if status and status != "active":
        return False
    term = _iso(_g(r, "Termination Date"))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", term) and term < today:
        return False
    return True


def to_rows(raw: list[dict], today: str) -> list[dict]:
    out = []
    for r in raw:
        if not _active(r, today):
            continue
        first, middle, last = _g(r, "First"), _g(r, "Middle"), _g(r, "Last")
        org = _g(r, "Name")
        person = person_name(first, middle, last)
        is_person = _g(r, "Classification").lower() == "individual" or (person and not org)
        out.append({
            "ext_id": _g(r, "SAM Number"),
            "name": person if is_person and person else org,
            "first": first, "middle": middle, "last": last,
            "business": "" if is_person else org,
            "npi": _g(r, "NPI"),
            "state": _g(r, "State / Province", "State/Province", "State"),
            "excl_type": _g(r, "Exclusion Type"),
            "excl_date": _iso(_g(r, "Active Date")),
            "termination_date": _iso(_g(r, "Termination Date")),
            "classification": _g(r, "Classification"),
            "exclusion_program": _g(r, "Exclusion Program"),
            "excluding_agency": _g(r, "Excluding Agency"),
            "ct_code": _g(r, "CT Code"),
            "country": _g(r, "Country"),
            "city": _g(r, "City"),
            "cage": _g(r, "CAGE"),
            "uei": _g(r, "Unique Entity ID"),
            "cross_reference": _g(r, "Cross-Reference")[:200],
        })
    return out


def fetch():
    as_of, content = _download()
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    return f"SAM.gov extract {as_of}", to_rows(_parse(content), today)
