"""OFAC sanctions screening from local database. 19,596 SDN entries.

Agents use this for compliance: check a name or entity before making
a payment, onboarding a vendor, or processing a transaction.
"""

import psycopg2
from core.config import settings

_conn = None


def _get_conn():
    global _conn
    if _conn is None or _conn.closed:
        kwargs = {"host": settings.fleet_db_host, "dbname": settings.fleet_db_name, "user": settings.fleet_db_user}
        if settings.fleet_db_password:
            kwargs["password"] = settings.fleet_db_password
        _conn = psycopg2.connect(**kwargs)
        _conn.autocommit = True
    return _conn


def screen_name(name: str, limit: int = 10) -> dict:
    """Screen a name against the OFAC SDN list.

    Returns matches with similarity scoring. A match does NOT mean the
    entity is sanctioned — it means further review is warranted.
    """
    global _conn

    for attempt in range(2):
        try:
            conn = _get_conn()
            cur = conn.cursor()

            name_upper = name.upper().strip()

            # Exact match
            cur.execute(
                "SELECT ent_num, sdn_name, sdn_type, program, remarks FROM fleet.ofac_sdn WHERE upper(sdn_name) = %s",
                (name_upper,)
            )
            exact = cur.fetchall()

            # Fuzzy match using trigram similarity
            cur.execute("""
                SELECT ent_num, sdn_name, sdn_type, program, remarks,
                       similarity(sdn_name, %s) as sim
                FROM fleet.ofac_sdn
                WHERE sdn_name %% %s
                ORDER BY sim DESC
                LIMIT %s
            """, (name, name, limit))
            fuzzy = cur.fetchall()
            cur.close()
            break
        except Exception:
            # Connection went stale — reset and retry once
            _conn = None
            if attempt == 1:
                raise

    matches = []
    seen = set()

    # Exact matches first
    for row in exact:
        seen.add(row[0])
        matches.append({
            "ent_num": row[0],
            "name": row[1],
            "type": row[2],
            "program": row[3],
            "remarks": row[4],
            "match_type": "exact",
            "similarity": 1.0,
        })

    # Then fuzzy matches
    for row in fuzzy:
        if row[0] in seen:
            continue
        matches.append({
            "ent_num": row[0],
            "name": row[1],
            "type": row[2],
            "program": row[3],
            "remarks": row[4],
            "match_type": "fuzzy",
            "similarity": round(float(row[5]), 3),
        })

    return {
        "query": name,
        "screened_against": "OFAC SDN",
        "total_sdn_entries": 19596,
        "match_count": len(matches),
        "matches": matches,
        "disclaimer": "A match indicates potential similarity only, not a confirmed sanctions hit. Always verify with official OFAC resources before acting.",
    }
