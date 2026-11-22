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
    global _total_count
    if _total_count is None:
        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM fleet.leie_exclusions")
            _total_count = cur.fetchone()[0]
            cur.close()
        except Exception:
            _total_count = 0
    return _total_count


def screen_name(name: str, limit: int = 10) -> dict:
    """Screen a name against the OIG LEIE exclusion list.

    Searches both individual names (lastname) and business names (busname).
    Returns matches with similarity scoring. A match does NOT mean the
    entity is definitely excluded -- it means further review is warranted.
    """
    global _conn

    for attempt in range(2):
        try:
            conn = _get_conn()
            cur = conn.cursor()

            name_upper = name.upper().strip()

            # Exact match on lastname or busname
            cur.execute("""
                SELECT id, lastname, firstname, midname, busname, general, specialty,
                       npi, excltype, excldate, reindate, state
                FROM fleet.leie_exclusions
                WHERE upper(lastname) = %s OR upper(busname) = %s
            """, (name_upper, name_upper))
            exact = cur.fetchall()

            # Fuzzy match using trigram similarity on both lastname and busname
            cur.execute("""
                SELECT id, lastname, firstname, midname, busname, general, specialty,
                       npi, excltype, excldate, reindate, state,
                       GREATEST(
                           similarity(COALESCE(lastname, ''), %s),
                           similarity(COALESCE(busname, ''), %s)
                       ) as sim
                FROM fleet.leie_exclusions
                WHERE lastname %% %s OR busname %% %s
                ORDER BY sim DESC
                LIMIT %s
            """, (name, name, name, name, limit))
            fuzzy = cur.fetchall()
            cur.close()
            break
        except Exception:
            # Connection went stale -- reset and retry once
            _conn = None
            if attempt == 1:
                raise

    matches = []
    seen = set()

    def _format_row(row, match_type, similarity):
        full_name = " ".join(filter(None, [row[1], row[2], row[3]])).strip()
        return {
            "id": row[0],
            "name": full_name or None,
            "busname": row[4] or None,
            "general": row[5] or None,
            "specialty": row[6] or None,
            "npi": row[7] or None,
            "excltype": row[8] or None,
            "excldate": row[9] or None,
            "reindate": row[10] or None,
            "state": row[11] or None,
            "match_type": match_type,
            "similarity": similarity,
        }

    # Exact matches first
    for row in exact:
        seen.add(row[0])
        matches.append(_format_row(row, "exact", 1.0))

    # Then fuzzy matches
    for row in fuzzy:
        if row[0] in seen:
            continue
        seen.add(row[0])
        matches.append(_format_row(row, "fuzzy", round(float(row[12]), 3)))

    return {
        "query": name,
        "screened_against": "OIG LEIE",
        "total_leie_entries": _get_total_count(),
        "match_count": len(matches),
        "matches": matches,
        "disclaimer": "A match indicates potential similarity only, not a confirmed exclusion. Always verify with the official OIG LEIE database before acting.",
    }
