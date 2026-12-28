"""Identity-confirmed matching for FCRA employment screening.

15 U.S.C. 1681e(b) requires "reasonable procedures to assure maximum possible
accuracy". Name-only matches are not enough (TransUnion v. Ramirez, Cortez v.
Trans Union; FTC v. InfoTrack). So a list record is reported only when it is
CONFIRMED:

- name score >= POTENTIAL_MATCH (0.86) and a full date of birth on the record
  equals the person's date of birth (OIG LEIE; OFAC SDN and Consolidated), or
- the NPI on the record equals the person's NPI and the name score >= WEAK_MATCH (0.80), or
- the license number and state on the record equal the person's and the name score >= 0.80,
and no identifier on the record conflicts (a different DOB or NPI vetoes it).

A year-only, "circa" or range date of birth confirms nothing. Unconfirmed
name similarities are never reported (that would itself be inaccurate
information about the person); instead every report carries the same coverage
note for each list, saying which identifiers can confirm a record there and
where to search by hand when they can't.

Obsolete information (1681c(a)(5); Grijalva v. ADP, 9th Cir. 2025): an exclusion
that is still in force is reported whatever its age, but for one listed more
than 7 years ago the reason and date are left out, unless the LEIE code is a
conviction (1128(a)(1)-(4), 1128(b)(1)-(3)).
"""

import re
from datetime import date, datetime

from core.name_match import POTENTIAL_MATCH, WEAK_MATCH, score

CONVICTION_CODES = {"1128a1", "1128a2", "1128a3", "1128a4", "1128b1", "1128b2", "1128b3"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                      "nov", "dec"], 1)}


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def _norm_license(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper()).lstrip("0")


def _parse_date(s) -> date | None:
    s = str(s or "").strip()
    if not s or set(s) <= {"0"}:
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s[:10] if "-" in s else s, fmt).date()
        except ValueError:
            pass
    return None


def full_dobs_from_remarks(remarks: str) -> list[date]:
    """Full dates of birth in an OFAC/CSL/UK remarks field ("DOB 21 Jan 1945"). Year-only,
    circa and range values are ignored: they confirm nothing."""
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


def _seven_years_ago() -> date:
    t = date.today()
    try:
        return t.replace(year=t.year - 7)
    except ValueError:
        return t.replace(year=t.year - 7, day=28)


def _present(list_name, list_as_of, how, excl_date, reason, conviction=False) -> dict:
    d = _parse_date(excl_date)
    old = d is not None and d < _seven_years_ago()
    rec = {"list": list_name, "list_as_of": list_as_of, "confirmed_by": how, "status": "listed (in force)"}
    if old and not conviction:
        rec["listed"] = "more than 7 years ago"
    else:
        rec["listed_date"] = d.isoformat() if d else (excl_date or None)
        if reason:
            rec["reason_as_published"] = reason
    return rec


def screen_person(p: dict) -> dict:
    """p: name, dob (YYYY-MM-DD), optional npi, license_number, license_state. Returns confirmed records."""
    from services.entity_verify import leie_local
    from services.entity_verify.ofac_local import screen_name as sanctions
    from core.exclusions_db import screen as exclusions
    from core import freshness

    name = p["name"]
    dob = _parse_date(p.get("dob"))
    npi = _digits(p.get("npi"))
    npi = npi if len(npi) == 10 else ""
    lic = _norm_license(p.get("license_number"))
    lic_state = (p.get("license_state") or "").strip().upper()
    confirmed = []

    # --- OIG LEIE (DOB on ~99% of individuals) ---
    conn = leie_local._get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT lastname, firstname, midname, npi, dob, excltype, excldate, reindate, waiverdate
        FROM fleet.leie_exclusions
        WHERE (lastname <> '' AND (lastname %% %s OR lastname <%% %s)) OR (%s <> '' AND npi = %s)
        LIMIT 400""", (name, name, npi, npi))
    rows = cur.fetchall()
    cur.close()
    leie_as_of = freshness.get("leie").get("source_last_modified")
    for last, first, mid, rnpi, rdob, code, edate, rein, waiver in rows:
        if _parse_date(rein):
            continue  # reinstated
        rname = " ".join(filter(None, [first, mid, last]))
        sc = score(name, rname)
        rdob_d = _parse_date(rdob)
        rnpi = rnpi if rnpi and rnpi != "0000000000" else ""
        if (dob and rdob_d and rdob_d != dob) or (npi and rnpi and rnpi != npi):
            continue  # a conflicting identifier vetoes the record
        how = None
        if dob and rdob_d == dob and sc >= POTENTIAL_MATCH:
            how = "name and date of birth"
        elif npi and rnpi == npi and sc >= WEAK_MATCH:
            how = "name and NPI"
        if how:
            rec = _present("HHS OIG List of Excluded Individuals/Entities (LEIE)", leie_as_of, how, edate,
                           f"Section {code}" if code else None, conviction=(code or "").lower() in CONVICTION_CODES)
            if _parse_date(waiver):
                rec["note"] = "OIG lists a waiver for this exclusion; see the LEIE entry."
            confirmed.append(rec)

    # --- Sanctions and export lists (OFAC, BIS, State, UK): name + full DOB only ---
    s = sanctions(name, limit=20)
    if dob:
        for m in s.get("matches", []):
            if (m.get("type") or "").lower() != "individual":
                continue
            if m.get("similarity", 0) < POTENTIAL_MATCH:
                continue
            if dob in full_dobs_from_remarks(m.get("remarks") or ""):
                confirmed.append({"list": m.get("list") or "OFAC sanctions list", "list_as_of": s.get("list_as_of"),
                                  "confirmed_by": "name and date of birth", "status": "listed",
                                  "program": m.get("program")})

    # --- SAM.gov, state Medicaid lists, CMS revocations: NPI or license ---
    e = exclusions(name, npi=npi or None, limit=50)
    for m in e.get("matches", []) + e.get("weak_matches", []):
        sc = m.get("similarity", 0) if m.get("match_type") != "npi" else max(
            score(name, m.get("name") or ""), score(name, m.get("business") or ""))
        rnpi = _digits(m.get("npi"))
        if npi and rnpi and rnpi != npi:
            continue
        how = None
        if npi and rnpi == npi and sc >= WEAK_MATCH:
            how = "name and NPI"
        elif lic and _norm_license(m.get("license")) == lic and lic_state and (m.get("state") or "").upper() == lic_state \
                and sc >= WEAK_MATCH:
            how = "name and license number"
        if how:
            confirmed.append(_present(m["list"], m.get("list_as_of"), how, m.get("exclusion_date"),
                                      m.get("exclusion_type")))
    return {"confirmed_records": confirmed,
            "result": "RECORD FOUND" if confirmed else "NO CONFIRMED RECORD"}


def coverage_notes() -> list[dict]:
    """The same per-list note on every report: which identifiers can confirm a record on each list."""
    from core.exclusions_db import sources
    notes = [
        {"list": "HHS OIG LEIE", "confirms_with": "name and date of birth, or NPI"},
        {"list": "OFAC SDN and Consolidated (non-SDN) lists",
         "confirms_with": "name and full date of birth (entries with only a birth year, a circa or range date, "
                          "or no date of birth cannot be confirmed)"},
        {"list": "UK Sanctions List; BIS and State Department export lists",
         "confirms_with": "nothing: our copies of these lists carry no date of birth for individuals, so no record "
                          "can be confirmed here; search them yourself if your hiring needs them"},
    ]
    import sqlite3
    from core.exclusions_db import DB_PATH
    has = {}
    try:
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        for src, n_npi, n_lic in c.execute("SELECT source, sum(npi <> ''), sum(license <> '') FROM entries GROUP BY source"):
            has[src] = (n_npi or 0, n_lic or 0)
        c.close()
    except Exception:
        pass
    for s in sources():
        if s["source"] in ("cms_optout", "state_in"):
            continue  # information only, never a match
        n_npi, n_lic = has.get(s["source"], (0, 0))
        ways = [w for w, n in (("NPI", n_npi), ("license number and state", n_lic)) if n]
        notes.append({"list": s["source_name"],
                      "confirms_with": " or ".join(ways) if ways else
                      "nothing: this list publishes no NPI, license number or date of birth, so no record can be "
                      "confirmed here; search the list yourself",
                      "official_source": s.get("url")})
    return notes
