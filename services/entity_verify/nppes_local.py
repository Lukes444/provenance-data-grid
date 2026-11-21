"""Local NPPES lookup — queries our 9.89M provider database instead of the slow CMS API.

Instant responses from local PostgreSQL vs 1-2 second round trips to CMS.
Supports name search, NPI lookup, address-based search, and specialty filtering.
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


def search_providers_local(
    name: str = None,
    npi: str = None,
    city: str = None,
    state: str = None,
    zip_code: str = None,
    taxonomy: str = None,
    limit: int = 10,
) -> list[dict]:
    """Search local NPPES database. Much faster than CMS API."""
    conn = _get_conn()
    cur = conn.cursor()

    conditions = ["deactivation_date IS NULL"]  # Active only
    params = []

    if npi:
        conditions.append("npi = %s")
        params.append(npi)
    elif name:
        # Search both org name and last name using trigram similarity
        conditions.append("(org_name ILIKE %s OR last_name ILIKE %s)")
        pattern = f"%{name}%"
        params.extend([pattern, pattern])

    if state:
        conditions.append("practice_state = %s")
        params.append(state.upper())

    if city:
        conditions.append("practice_city ILIKE %s")
        params.append(city.upper())

    if zip_code:
        conditions.append("practice_zip LIKE %s")
        params.append(f"{zip_code[:5]}%")

    if taxonomy:
        conditions.append("taxonomy_code = %s")
        params.append(taxonomy)

    where = " AND ".join(conditions)
    params.append(limit)

    cur.execute(f"""
        SELECT npi, entity_type, org_name, first_name, last_name,
               practice_address_1, practice_address_2, practice_city,
               practice_state, practice_zip, taxonomy_code, enumeration_date
        FROM fleet.nppes_providers
        WHERE {where}
        ORDER BY org_name NULLS LAST, last_name NULLS LAST
        LIMIT %s
    """, params)

    rows = cur.fetchall()
    cur.close()

    results = []
    for row in rows:
        entity_type = "organization" if row[1] == "2" else "individual"
        name_display = row[2] if row[2] else f"{row[3] or ''} {row[4] or ''}".strip()

        addr_parts = [row[5]]
        if row[6]:
            addr_parts.append(row[6])

        results.append({
            "npi": row[0],
            "name": name_display,
            "entity_type": entity_type,
            "source": "nppes_local",
            "type": "healthcare_provider",
            "address": {
                "street": ", ".join(addr_parts),
                "city": row[7],
                "state": row[8],
                "zip": row[9],
            },
            "taxonomy_code": row[10],
            "enumeration_date": row[11],
        })

    return results


def providers_at_address(address: str, city: str, state: str, limit: int = 20) -> list[dict]:
    """Find all healthcare providers at a specific address."""
    conn = _get_conn()
    cur = conn.cursor()

    # Normalize for matching
    address_upper = address.upper().strip()

    cur.execute("""
        SELECT npi, entity_type, org_name, first_name, last_name,
               practice_address_1, practice_city, practice_state,
               practice_zip, taxonomy_code
        FROM fleet.nppes_providers
        WHERE deactivation_date IS NULL
          AND practice_state = %s
          AND practice_city = %s
          AND practice_address_1 = %s
        ORDER BY org_name NULLS LAST
        LIMIT %s
    """, (state.upper(), city.upper(), address_upper, limit))

    rows = cur.fetchall()
    cur.close()

    results = []
    for row in rows:
        entity_type = "organization" if row[1] == "2" else "individual"
        name_display = row[2] if row[2] else f"{row[3] or ''} {row[4] or ''}".strip()

        results.append({
            "npi": row[0],
            "name": name_display,
            "entity_type": entity_type,
            "address": f"{row[5]}, {row[6]}, {row[7]} {row[8]}",
            "taxonomy_code": row[9],
        })

    return results


def provider_count_by_state() -> dict:
    """Get count of active providers per state."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT practice_state, count(*)
        FROM fleet.nppes_providers
        WHERE deactivation_date IS NULL AND practice_state IS NOT NULL
        GROUP BY practice_state
        ORDER BY count(*) DESC
    """)
    rows = cur.fetchall()
    cur.close()
    return {row[0]: row[1] for row in rows}
