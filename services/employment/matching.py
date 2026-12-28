"""Identity-confirmed matching for FCRA employment screening.

15 U.S.C. 1681e(b) requires "reasonable procedures to assure maximum possible
accuracy". Name-only matches are not enough (TransUnion v. Ramirez, Cortez v.
Trans Union; FTC v. InfoTrack). So a list record is reported only when it is
CONFIRMED and no identifier on it conflicts (a different DOB or NPI vetoes it):

- OIG LEIE: name score >= 0.86 and the record's full DOB equals the person's;
  or the record's NPI equals the person's and the name score >= 0.80.
- OFAC SDN and Consolidated lists: name score >= 0.86 and a full DOB in the
  entry equals the person's. Year-only, "circa" and range DOBs confirm nothing.
  The UK, BIS and State Department lists carry no DOB in our copy, so nothing
  there can be confirmed.
- SAM.gov, state lists, CMS revocations: NPI equal (name >= 0.80), or license
  number and state equal (name >= 0.80).
NPI with a 0.80 name score (not 0.86) is a deliberate choice: the NPI is a
unique identifier; the name check only guards against a mistyped NPI.

Unconfirmed name similarities are never reported (they would be inaccurate
information about the person). Each report carries the same coverage note for
every list instead.

Obsolete information (1681c(a)(5); Grijalva v. ADP, 9th Cir. 2025): an exclusion
that is still in force (LEIE, SAM.gov) is reported whatever its age, without its
date or reason when listed more than 7 years ago, unless the LEIE code is a
conviction (1128(a)(1)-(4), 1128(b)(1)-(3)). State and CMS actions are treated as
events: left out when more than 7 years old. CMS revocations whose re-enrollment
bar has ended, and Connecticut actions whose period has ended, are left out. A
date that can't be read counts as old.

Disputes: a record deleted after a dispute (core.fcra_store suppressions) is
never reported again for that person.

1681k(a)(2) strict procedures: every list is the latest official version,
replaced whole by the refresh jobs; list_freshness() refuses to report when a
list is missing or hasn't been checked against its source recently.
"""

import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

from core.name_match import POTENTIAL_MATCH, WEAK_MATCH, score

CONVICTION_CODES = {"1128a1", "1128a2", "1128a3", "1128a4", "1128b1", "1128b2", "1128b3"}
ONGOING_SOURCES = {"sam"}            # besides LEIE: an exclusion in force, reportable at any age
SKIP_SOURCES = {"cms_optout", "state_in"}  # information only, never a match
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                      "nov", "dec"], 1)}
FRESH_LIMITS = {"ofac_checked": timedelta(days=2), "leie_checked": timedelta(days=2),
                "leie_published": timedelta(days=45), "exclusions_loaded": timedelta(days=3)}


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def _norm_license(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper()).lstrip("0")


def _parse_date(s) -> date | None:
    s = str(s or "").strip()
    if not s or set(s) <= {"0", "-", "/"}:
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def full_dobs_from_remarks(remarks: str) -> list[date]:
    out = []
    for m in re.finditer(r"DOB\s+([^;]+)", remarks or "", re.I):
        val = m.group(1).strip()
        if re.search(r"circa|to\b|\bor\b|-\s*\d{4}", val, re.I):
            continue
        d = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})", val)
        if d and d.group(2).lower() in MONTHS:
            try:
                out.append(date(int(d.group(3)), MONTHS[d.group(2).lower()], int(d.group(1))))
            except ValueError:
                pass
    return out


def _cutoff() -> date:
    t = date.today()
    try:
        return t.replace(year=t.year - 7)
    except ValueError:
        return t.replace(year=t.year - 7, day=28)


def _is_old(d: date | None) -> bool:
    return d is None or d < _cutoff()  # unreadable counts as old


def _ongoing(list_name, list_as_of, how, excl_date, reason, key, conviction=False) -> dict:
    d = _parse_date(excl_date)
    rec = {"list": list_name, "list_as_of": list_as_of, "confirmed_by": how, "status": "listed (in force)",
           "record_key": key}
    if _is_old(d) and not conviction:
        rec["listed"] = "more than 7 years ago, or date not published"
    else:
        rec["listed_date"] = d.isoformat()
        if reason:
            rec["reason_as_published"] = reason
    return rec


def list_freshness() -> list[str]:
    """Problems that block a report: a list missing, or not checked against its source recently (1681k strict
    procedures). Empty list = OK."""
    from core import freshness
    from core.exclusions_db import sources
    now = datetime.now(timezone.utc)
    problems = []

    def _ts(v):
        try:
            return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            return None

    for name, label in (("ofac", "OFAC"), ("leie", "OIG LEIE")):
        f = freshness.get(name)
        chk = _ts(f.get("checked_at") or "")
        if not chk or now - chk > FRESH_LIMITS[f"{name}_checked"]:
            problems.append(f"{label} has not been checked against its source in the last "
                            f"{FRESH_LIMITS[name + '_checked'].days} days")
    from email.utils import parsedate_to_datetime
    try:
        pub = parsedate_to_datetime(freshness.get("leie").get("source_last_modified"))
        if now - pub > FRESH_LIMITS["leie_published"]:
            problems.append("OIG LEIE file is older than 45 days")
    except (TypeError, ValueError):
        problems.append("OIG LEIE publication date unknown")
    srcs = [s for s in sources() if s["source"] not in SKIP_SOURCES]
    if not srcs:
        problems.append("exclusion lists database unavailable")
    for s in srcs:
        t = _ts(s.get("loaded_at") or "")
        if not t or now - t > FRESH_LIMITS["exclusions_loaded"]:
            problems.append(f"{s['source_name']} not refreshed in the last 3 days")
    return problems


def _exclusion_candidates(name: str, npi: str, lic: str, lic_state: str) -> list[dict]:
    """Every exclusions-db row that could confirm: by NPI, by license+state, plus name candidates."""
    from core.exclusions_db import DB_PATH, sources
    names = {s["source"]: s for s in sources()}
    rows = []
    c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cols = ("source", "ext_id", "name", "business", "npi", "license", "state", "excl_type", "excl_date", "detail")
        q = f"SELECT {', '.join(cols)} FROM entries WHERE "
        if npi:
            rows += [dict(zip(cols, r)) for r in c.execute(q + "npi = ?", (npi,))]
        if lic and lic_state:
            for r in c.execute(q + "state = ? AND license <> ''", (lic_state,)):
                d = dict(zip(cols, r))
                if _norm_license(d["license"]) == lic:
                    rows.append(d)
    finally:
        c.close()
    for r in rows:
        s = names.get(r["source"], {})
        r["list"], r["list_as_of"] = s.get("source_name") or r["source"], s.get("list_as_of")
    return rows


def screen_person(p: dict, suppressed: set[str] | None = None) -> dict:
    """p: name, dob (YYYY-MM-DD), optional npi, license_number, license_state. Returns confirmed records."""
    import json
    from services.entity_verify import leie_local
    from services.entity_verify.ofac_local import screen_name as sanctions
    from core import freshness

    suppressed = suppressed or set()
    name = p["name"]
    dob = _parse_date(p.get("dob"))
    npi = _digits(p.get("npi"))
    npi = npi if len(npi) == 10 else ""
    lic = _norm_license(p.get("license_number"))
    lic_state = (p.get("license_state") or "").strip().upper()
    confirmed = []

    # --- OIG LEIE: candidates by DOB or NPI (complete for those identifiers), names scored here ---
    conn = leie_local._get_conn()
    cur = conn.cursor()
    cur.execute("""SELECT lastname, firstname, midname, npi, dob, excltype, excldate, reindate, waiverdate
                   FROM fleet.leie_exclusions
                   WHERE (lastname <> '' AND dob = %s) OR (%s <> '' AND npi = %s)""",
                (dob.strftime("%Y%m%d") if dob else "-", npi, npi))
    rows = cur.fetchall()
    cur.close()
    leie_as_of = freshness.get("leie").get("source_last_modified")
    for last, first, mid, rnpi, rdob, code, edate, rein, waiver in rows:
        if _parse_date(rein):
            continue
        rname = " ".join(filter(None, [first, mid, last]))
        sc = score(name, rname)
        rdob_d = _parse_date(rdob)
        rnpi = rnpi if rnpi and rnpi != "0000000000" else ""
        if (dob and rdob_d and rdob_d != dob) or (npi and rnpi and rnpi != npi):
            continue
        how = None
        if dob and rdob_d == dob and sc >= POTENTIAL_MATCH:
            how = "name and date of birth"
        elif npi and rnpi == npi and sc >= WEAK_MATCH:
            how = "name and NPI"
        key = f"leie:{last}|{first}|{rdob}|{edate}".upper()
        if how and key not in suppressed:
            rec = _ongoing("HHS OIG List of Excluded Individuals/Entities (LEIE)", leie_as_of, how, edate,
                           f"Section {code}" if code else None, key,
                           conviction=(code or "").lower() in CONVICTION_CODES)
            if _parse_date(waiver):
                rec["note"] = "OIG lists a waiver for this exclusion; see the LEIE entry."
            confirmed.append(rec)

    # --- OFAC SDN and Consolidated: name + full DOB ---
    if dob:
        s = sanctions(name, limit=50)
        for m in s.get("matches", []):
            if (m.get("type") or "") != "individual" or not (m.get("list") or "").startswith("OFAC"):
                continue
            if m.get("similarity", 0) < POTENTIAL_MATCH:
                continue
            key = f"ofac:{m.get('ent_num')}"
            if dob in full_dobs_from_remarks(m.get("remarks") or "") and key not in suppressed:
                confirmed.append({"list": m["list"], "list_as_of": s.get("list_as_of"),
                                  "confirmed_by": "name and date of birth", "status": "listed",
                                  "program": m.get("program"), "record_key": key})

    # --- SAM.gov, state lists, CMS revocations: NPI or license + state ---
    today = date.today()
    seen = set()
    for m in _exclusion_candidates(name, npi, lic, lic_state):
        if m["source"] in SKIP_SOURCES:
            continue
        sc = max(score(name, m.get("name") or ""), score(name, m.get("business") or ""))
        rnpi = _digits(m.get("npi"))
        if npi and rnpi and rnpi != npi:
            continue
        how = None
        if npi and rnpi == npi and sc >= WEAK_MATCH:
            how = "name and NPI"
        elif lic and _norm_license(m.get("license")) == lic and (m.get("state") or "").upper() == lic_state \
                and sc >= WEAK_MATCH:
            how = "name and license number"
        if not how:
            continue
        key = f"{m['source']}:{m.get('ext_id') or m.get('name')}|{rnpi}|{m.get('excl_date')}".upper()
        if key in suppressed or key in seen:
            continue
        seen.add(key)
        detail = json.loads(m["detail"]) if m.get("detail") else {}
        d = _parse_date(m.get("excl_date"))
        if m["source"] in ONGOING_SOURCES:
            confirmed.append(_ongoing(m["list"], m.get("list_as_of"), how, m.get("excl_date"), m.get("excl_type"), key))
            continue
        # events: CMS revocations, state actions
        bar = _parse_date(detail.get("reenrollment_bar_expires"))
        period_end = _parse_date(detail.get("period_end"))
        if (bar and bar < today) or (period_end and period_end < today) or _is_old(d):
            continue
        confirmed.append({"list": m["list"], "list_as_of": m.get("list_as_of"), "confirmed_by": how,
                          "status": "listed", "listed_date": d.isoformat(),
                          "reason_as_published": m.get("excl_type") or None, "record_key": key})
    return {"confirmed_records": confirmed, "result": "RECORD FOUND" if confirmed else "NO CONFIRMED RECORD"}


def coverage_notes() -> list[dict]:
    """The same per-list note on every report: which identifiers can confirm a record on each list."""
    from core.exclusions_db import DB_PATH, sources
    notes = [
        {"list": "HHS OIG LEIE", "confirms_with": "name and date of birth, or NPI"},
        {"list": "OFAC SDN and Consolidated (non-SDN) lists",
         "confirms_with": "name and full date of birth (entries with only a birth year, a circa or range date, "
                          "or no date of birth cannot be confirmed)"},
        {"list": "UK Sanctions List; BIS and State Department export lists",
         "confirms_with": "nothing: our copies of these lists carry no date of birth for individuals, so no record "
                          "can be confirmed here; search them yourself if your hiring needs them"},
    ]
    has = {}
    try:
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        for src, n_npi, n_lic in c.execute("SELECT source, sum(npi <> ''), sum(license <> '') FROM entries GROUP BY source"):
            has[src] = (n_npi or 0, n_lic or 0)
        c.close()
    except Exception:
        pass
    for s in sources():
        if s["source"] in SKIP_SOURCES:
            continue
        n_npi, n_lic = has.get(s["source"], (0, 0))
        ways = [w for w, n in (("NPI", n_npi), ("license number and state", n_lic)) if n]
        notes.append({"list": s["source_name"],
                      "confirms_with": " or ".join(ways) if ways else
                      "nothing: this list publishes no NPI, license number or date of birth, so no record can be "
                      "confirmed here; search the list yourself",
                      "official_source": s.get("url")})
    return notes
