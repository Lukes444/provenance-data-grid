"""Read-only adapter for NE Provenance property data.

NEVER writes to NE Provenance tables. Connects directly via psycopg2
to the local neprovenance database.
"""

import psycopg2
from core.config import settings

NEP_AVAILABLE = False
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


# State FIPS codes for filtering
STATE_FIPS = {
    "CT": "09",
    "MA": "25",
    "ME": "23",
    "NH": "33",
    "RI": "44",
    "VT": "50",
}


async def lookup_address(address: str, state: str) -> dict | None:
    """Look up property data for a street address in New England.

    Returns basic property information from NE Provenance's parcel system.
    Read-only — no writes, no modifications.
    """
    if not NEP_AVAILABLE:
        return {
            "address": address,
            "state": state,
            "note": "NE Provenance database not available",
            "data": None,
        }

    state_fips = STATE_FIPS.get(state)
    if not state_fips:
        return None

    import asyncio
    return await asyncio.get_event_loop().run_in_executor(
        None, _sync_lookup, address, state, state_fips
    )


def _sync_lookup(address: str, state: str, state_fips: str) -> dict | None:
    """Synchronous DB lookup (run in executor for async compat)."""
    conn = _get_conn()
    cur = conn.cursor()

    # Normalize address to uppercase for matching
    normalized = address.upper().strip()
    for long, short in [("STREET", "ST"), ("AVENUE", "AVE"), ("BOULEVARD", "BLVD"),
                        ("DRIVE", "DR"), ("LANE", "LN"), ("ROAD", "RD"),
                        ("COURT", "CT"), ("PLACE", "PL"), ("CIRCLE", "CIR")]:
        normalized = normalized.replace(f" {long}", f" {short}")

    cur.execute("""
        SELECT
            pa.address_full, pa.city, pa.state, pa.zip,
            np.nep_property_type, np.nep_year_built, np.nep_assessed_total,
            np.nep_building_count, np.nep_living_area_sqft, np.nep_lot_size_acres,
            np.nep_owner_name, np.nep_owner_occupied, np.nep_fire_protection_grade,
            np.nep_commercial_use_flag, np.nep_owner_type, np.nep_stories
        FROM parcels p
        JOIN parcel_addresses pa ON p.parcel_uuid = pa.parcel_uuid
        LEFT JOIN nep_property np ON p.parcel_uuid = np.parcel_uuid
        WHERE p.state_fips = %s AND pa.address_full = %s
        LIMIT 1
    """, (state_fips, normalized))

    row = cur.fetchone()
    cur.close()

    if row is None:
        return None

    return {
        "address": row[0],
        "city": row[1],
        "state": row[2],
        "zip": row[3],
        "property": {
            "type": row[4],
            "year_built": row[5],
            "assessed_value": float(row[6]) if row[6] else None,
            "building_count": row[7],
            "living_area_sqft": row[8],
            "lot_size_acres": float(row[9]) if row[9] else None,
            "owner_name": row[10],
            "owner_occupied": row[11],
            "fire_protection_grade": row[12],
            "commercial_use": row[13],
            "owner_type": row[14],
            "stories": float(row[15]) if row[15] else None,
        },
    }
