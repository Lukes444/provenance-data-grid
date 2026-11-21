"""Local SEC company lookup from cached tickers file. Instant, no API calls."""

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


def search_sec_local(name: str, limit: int = 10) -> list[dict]:
    """Search SEC companies by name or ticker. Local DB, instant."""
    conn = _get_conn()
    cur = conn.cursor()

    # Try exact ticker match first
    cur.execute(
        "SELECT cik, ticker, company_name FROM fleet.sec_companies WHERE ticker = %s",
        (name.upper(),)
    )
    row = cur.fetchone()
    if row:
        cur.close()
        return [{
            "name": row[2],
            "source": "sec_local",
            "identifiers": {"cik": row[0], "ticker": row[1]},
            "type": "public_company",
        }]

    # Fuzzy name search
    cur.execute(
        "SELECT cik, ticker, company_name FROM fleet.sec_companies WHERE company_name ILIKE %s ORDER BY company_name LIMIT %s",
        (f"%{name}%", limit)
    )
    rows = cur.fetchall()
    cur.close()

    return [{
        "name": row[2],
        "source": "sec_local",
        "identifiers": {"cik": row[0], "ticker": row[1]},
        "type": "public_company",
    } for row in rows]
