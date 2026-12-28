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
    """An exclusion still in force (LEIE, SAM.gov): reported at any age. Its date and reason are left out when it
    was listed more than 7 years ago or the date can't be read, unless the reason is a criminal conviction."""
    d = _parse_date(excl_date)
    rec = {"list": list_name, "list_as_of": list_as_of, "confirmed_by": how, "status": "listed (in force)",
           "record_key": key}
    if d is None:
        rec["listed"] = "date not published"
    elif _is_old(d) and not conviction:
        rec["listed"] = "more than 7 years ago"
        return rec
    else:
        rec["listed_date"] = d.isoformat()
    if reason and (conviction or (d is not None and not _is_old(d))):
        rec["reason_as_published"] = reason
    return rec


def list_freshness() -> tuple[list[str], set[str]]:
    """(blocking problems, stale exclusion sources). OFAC or LEIE not checked recently, or the exclusions database
    missing, blocks every report (1681k strict procedures). A state, SAM or CMS list that hasn't refreshed in 3 days
    is left out of the screen and named as not checked on each report, instead of closing the service."""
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
    stale = set()
    for s in srcs:
        t = _ts(s.get("loaded_at") or "")
        if not t or now - t > FRESH_LIMITS["exclusions_loaded"]:
            stale.add(s["source"])
    return problems, stale


def _exclusion_candidates(name: str, npi: str, lic: str, lic_state: str) -> list[dict]:
    """Every exclusions-db row that could confirm: by NPI, by license+state, plus name candidates."""
    from core.exclusions_db import DB_PATH, sources
    names = {s["source"]: s for s in sources()}
    rows = []
    c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cols = ("source", "ext_id", "name", "business", "npi", "license", "state", "excl_type", "excl_date", "detail",
                "reinstated_date")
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


END_KEYS = ("exclusion_end", "period_end", "sanction_end", "expiration", "end_date", "reenrollment_bar_expires")


def _ended(m: dict, detail: dict, today: date) -> bool:
    """A published end, expiry or reinstatement date in the past means the record no longer applies."""
    for v in [m.get("reinstated_date")] + [detail.get(k) for k in END_KEYS]:
        d = _parse_date(v)
        if d and d < today:
            return True
    return False


def screen_person(p: dict, suppressed: set[str] | None = None, skip_sources: set[str] | None = None) -> dict:
    """p: name, dob (YYYY-MM-DD), optional npi, license_number, license_state. Returns confirmed records.
    suppressed: keyed hashes of records deleted after a dispute (core.fcra_store.suppressed_keys).
    skip_sources: exclusion sources left out because they are not current (named on the report)."""
    from core.fcra_store import record_hash
    import json
    from services.entity_verify import leie_local
    from services.entity_verify.ofac_local import screen_name as sanctions
    from core import freshness

    suppressed = suppressed or set()
    skip_sources = skip_sources or set()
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
        if how and record_hash(key) not in suppressed:
            rec = _ongoing("HHS OIG List of Excluded Individuals/Entities (LEIE)", leie_as_of, how, edate,
                           f"Section {code}" if code else None, key,
                           conviction=(code or "").lower() in CONVICTION_CODES)
            if _parse_date(waiver):
                rec["note"] = "OIG lists a waiver for this exclusion; see the LEIE entry."
            confirmed.append(rec)

    # --- OFAC SDN and Consolidated: candidates by DOB (complete), names and aliases scored here ---
    if dob:
        mon = date(2000, dob.month, 1).strftime("%b")
        pats = [f"%DOB {dob.day:02d} {mon} {dob.year}%", f"%DOB {dob.day} {mon} {dob.year}%"]
        cur = conn.cursor()
        cur.execute("""SELECT ent_num, sdn_name, program, remarks FROM fleet.ofac_sdn
                       WHERE sdn_type = 'individual' AND ent_num !~ ':' AND (remarks ILIKE %s OR remarks ILIKE %s)""",
                    pats)
        primaries = cur.fetchall()
        aliases = {}
        if primaries:
            ids = [r[0] for r in primaries]
            cur.execute("SELECT split_part(ent_num, ':aka:', 1), sdn_name FROM fleet.ofac_sdn "
                        "WHERE split_part(ent_num, ':aka:', 1) = ANY(%s) AND ent_num LIKE '%%:aka:%%'", (ids,))
            for eid, alias in cur.fetchall():
                aliases.setdefault(eid, []).append(alias)
        cur.close()
        ofac_as_of = freshness.get("ofac").get("source_last_modified")
        for ent, sdn_name, program, remarks in primaries:
            if dob not in full_dobs_from_remarks(remarks or ""):
                continue
            def _variants(n):
                parts = [x.strip() for x in (n or "").split(",")]
                return [n] + ([parts[1] + " " + parts[0]] if len(parts) == 2 else [])
            best = max(score(name, v) for n in [sdn_name] + aliases.get(ent, []) for v in _variants(n))
            key = f"ofac:{ent}"
            if best >= POTENTIAL_MATCH and record_hash(key) not in suppressed:
                lst = "OFAC Consolidated (non-SDN)" if ent.startswith("cons:") else "OFAC SDN"
                confirmed.append({"list": lst, "list_as_of": ofac_as_of, "confirmed_by": "name and date of birth",
                                  "status": "listed", "program": program, "record_key": key})

    # --- SAM.gov, state lists, CMS revocations: NPI or license + state ---
    today = date.today()
    seen = set()
    for m in _exclusion_candidates(name, npi, lic, lic_state):
        if m["source"] in SKIP_SOURCES or m["source"] in skip_sources:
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
        detail = json.loads(m["detail"]) if m.get("detail") else {}
        if _ended(m, detail, today):
            continue  # before de-duplication, so an ended row can't hide a live one with the same key
        # Stable across list reloads and loader changes: the published identifier plus the published date
        # (normalized), not the loader's formatted name. A record is suppressed under either identifier form.
        d = _parse_date(m.get("excl_date"))
        dkey = d.isoformat() if d else (m.get("excl_date") or "").strip()
        forms = [f"{m['source']}:npi={rnpi}:{dkey}".upper() if rnpi else None,
                 f"{m['source']}:license={_norm_license(m.get('license'))}:{dkey}".upper() if m.get("license") else None]
        forms = [f for f in forms if f]
        key = forms[0] if how == "name and NPI" or len(forms) == 1 else forms[-1]
        if any(record_hash(f) in suppressed for f in forms) or key in seen:
            continue
        seen.add(key)
        if m["source"] in ONGOING_SOURCES:
            confirmed.append(_ongoing(m["list"], m.get("list_as_of"), how, m.get("excl_date"), m.get("excl_type"), key))
            continue
        # events: CMS revocations, state actions (ended ones already left out above)
        if _is_old(d):
            continue
        confirmed.append({"list": m["list"], "list_as_of": m.get("list_as_of"), "confirmed_by": how,
                          "status": "listed", "listed_date": d.isoformat(),
                          "reason_as_published": m.get("excl_type") or None, "record_key": key})
    return {"confirmed_records": confirmed, "result": "RECORD FOUND" if confirmed else "NO CONFIRMED RECORD"}


def coverage_notes(skip_sources: set[str] | None = None) -> list[dict]:
    """The same per-list note on every report: which identifiers can confirm a record on each list."""
    skip_sources = skip_sources or set()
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
        if s["source"] in skip_sources:
            notes.append({"list": s["source_name"], "confirms_with": "NOT CHECKED in this report: the list has not "
                          "refreshed from its official source in the last 3 days; search it yourself",
                          "official_source": s.get("url")})
            continue
        notes.append({"list": s["source_name"],
                      "confirms_with": " or ".join(ways) if ways else
                      "nothing: this list publishes no NPI, license number or date of birth, so no record can be "
                      "confirmed here; search the list yourself",
                      "official_source": s.get("url")})
    return notes
