"""OIG LEIE exclusion screening from local database.

The List of Excluded Individuals/Entities (LEIE) contains healthcare providers
and entities excluded from participating in Federal healthcare programs (Medicare,
Medicaid, CHIP, etc.). Agents use this for credentialing, compliance, and
provider verification workflows.

Source: https://oig.hhs.gov/exclusions/exclusions_list.asp
"""

import psycopg2
from core.config import settings

_conn = None
_total_count = None
_total_at = 0.0


def _get_conn():
    global _conn
    if _conn is None or _conn.closed:
        kwargs = {"host": settings.fleet_db_host, "dbname": settings.fleet_db_name, "user": settings.fleet_db_user}
        if settings.fleet_db_password:
            kwargs["password"] = settings.fleet_db_password
        _conn = psycopg2.connect(**kwargs)
        _conn.autocommit = True
    return _conn


def _get_total_count():
    global _total_count, _total_at
    import time
    if _total_count is None or time.time() - _total_at > 600:
        _total_at = time.time()
        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM fleet.leie_exclusions")
            _total_count = cur.fetchone()[0]
            cur.close()
        except Exception:
            _total_count = 0
    return _total_count


def screen_name(name: str, limit: int = 10, npi: str | None = None) -> dict:
    """Screen a person or business name (and optionally an NPI) against the OIG LEIE.

    Candidates come from the database (surname or business name similar to a
    word in the query); each is scored on the full name with core.name_match.
    An NPI that matches an excluded NPI is always reported.
    """
    global _conn
    q = (name or "").strip()
    from core.screen_context import subject, ORG_NOTE, PERSON_NOTE
    if subject() == "person":
        return {"query": name, "npi": npi, "screened_against": "OIG LEIE", "status": "NOT_CHECKED",
                "match_count": 0, "matches": [], "weak_match_count": 0, "weak_matches": [],
                "subject_filter": PERSON_NOTE}
    for attempt in range(2):
        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT id, lastname, firstname, midname, busname, general, specialty,
                       npi, excltype, excldate, reindate, state
                FROM fleet.leie_exclusions
                WHERE (lastname <> '' AND (lastname %% %s OR lastname <%% %s))
                   OR (busname <> '' AND (busname %% %s OR %s <%% busname))
                   OR (%s <> '' AND npi = %s)
                LIMIT 400
            """, (q, q, q, q, npi or "", npi or ""))
            cands = cur.fetchall()
            cur.close()
            break
        except Exception:
            _conn = None
            if attempt == 1:
                raise

    from core.name_match import POTENTIAL_MATCH, WEAK_MATCH, score, is_exact
    from core import freshness

    scored = []
    for row in cands:
        person = " ".join(filter(None, [row[2], row[3], row[1]])).strip()
        cand_name = row[4] or person
        sc = score(q, cand_name) if q else 0.0
        npi_hit = bool(npi) and row[7] == npi
        if sc >= WEAK_MATCH or npi_hit:
            scored.append((1.0 if npi_hit else sc, row, person, cand_name, npi_hit))
    scored.sort(key=lambda x: -x[0])

    matches = [{
        "id": row[0],
        "name": person or None,
        "busname": row[4] or None,
        "general": row[5] or None,
        "specialty": row[6] or None,
        "npi": row[7] if row[7] and row[7] != "0000000000" else None,
        "excltype": row[8] or None,
        "excldate": row[9] or None,
        "reindate": row[10] if row[10] and row[10] != "00000000" else None,
        "state": row[11] or None,
        "match_type": "npi" if npi_hit else ("exact" if is_exact(q, cand_name) else "fuzzy"),
        "similarity": round(sc, 3),
    } for sc, row, person, cand_name, npi_hit in scored]

    subject_note = None
    if subject() == "organization":
        matches = [m for m in matches if m["busname"] and not m["name"]]
        subject_note = ORG_NOTE
    weak = [m for m in matches if m["match_type"] != "npi" and m["similarity"] < POTENTIAL_MATCH]
    matches = [m for m in matches if m["match_type"] == "npi" or m["similarity"] >= POTENTIAL_MATCH]
    fresh = freshness.get("leie")
    return {
        "query": name,
        "npi": npi,
        "screened_against": "OIG LEIE",
        "total_leie_entries": _get_total_count(),
        "list_as_of": fresh.get("source_last_modified"),
        "list_loaded_at": fresh.get("loaded_at"),
        "match_threshold": POTENTIAL_MATCH,
        "match_count": len(matches),
        "matches": matches[:limit],
        "weak_match_count": len(weak),
        "weak_matches": weak[:limit],
        **({"subject_filter": subject_note} if subject_note else {}),
        "disclaimer": "A potential match is not a confirmed exclusion. Weak matches (a partial name) do not flag. OIG says to verify a name match with "
                      "the SSN or EIN on the official LEIE search (exclusions.oig.hhs.gov) before acting.",
    }
