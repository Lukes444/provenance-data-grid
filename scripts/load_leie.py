#!/usr/bin/env python3
"""Load OIG LEIE (List of Excluded Individuals/Entities) into fleet.leie_exclusions.

Healthcare exclusion screening is critical for agents doing provider verification,
credentialing, and compliance checks. Excluded individuals/entities cannot
participate in any Federal healthcare programs.

Download first:
    curl -o data/leie_updated.csv https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv

Usage: python scripts/load_leie.py
"""

import csv
import psycopg2

LEIE_PATH = "/main/Non-NEP-projects/fleet/data/leie_updated.csv"
DB_PARAMS = {"host": "/var/run/postgresql", "dbname": "neprovenance", "user": "mluekens"}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fleet.leie_exclusions (
    id SERIAL PRIMARY KEY,
    lastname TEXT,
    firstname TEXT,
    midname TEXT,
    busname TEXT,
    general TEXT,
    specialty TEXT,
    upin TEXT,
    npi TEXT,
    dob TEXT,
    address TEXT,
    city TEXT,
    state TEXT,
    zip TEXT,
    excltype TEXT,
    excldate TEXT,
    reindate TEXT,
    waiverdate TEXT,
    wvrstate TEXT,
    loaded_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_leie_lastname ON fleet.leie_exclusions USING gin (lastname gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_leie_busname ON fleet.leie_exclusions USING gin (busname gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_leie_npi ON fleet.leie_exclusions (npi);
CREATE INDEX IF NOT EXISTS idx_leie_state ON fleet.leie_exclusions (state);
CREATE INDEX IF NOT EXISTS idx_leie_excltype ON fleet.leie_exclusions (excltype);
"""

INSERT_SQL = """
INSERT INTO fleet.leie_exclusions (lastname, firstname, midname, busname, general, specialty,
                                    upin, npi, dob, address, city, state, zip,
                                    excltype, excldate, reindate, waiverdate, wvrstate)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def main():
    conn = psycopg2.connect(**DB_PARAMS)
    conn.autocommit = True
    cur = conn.cursor()

    # Ensure pg_trgm extension exists
    cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Drop and recreate for clean reload
    cur.execute("DROP TABLE IF EXISTS fleet.leie_exclusions")
    cur.execute(CREATE_TABLE)

    count = 0
    skipped = 0
    with open(LEIE_PATH, encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header = next(reader, None)  # Skip header row
        if header:
            print(f"CSV columns ({len(header)}): {header}")

        for row in reader:
            if len(row) < 18:
                row.extend([""] * (18 - len(row)))
            try:
                cur.execute(INSERT_SQL, tuple(row[:18]))
                count += 1
            except Exception as e:
                skipped += 1
                if skipped <= 3:
                    print(f"  Skipped row: {e}")
                continue

    print(f"\nLoaded {count} LEIE exclusion entries (skipped {skipped})")
    cur.execute("SELECT count(*) FROM fleet.leie_exclusions")
    print(f"Total in fleet.leie_exclusions: {cur.fetchone()[0]}")

    # Show breakdown by exclusion type
    cur.execute("""
        SELECT excltype, count(*)
        FROM fleet.leie_exclusions
        GROUP BY excltype
        ORDER BY count(*) DESC
    """)
    print("\nExclusion types:")
    for row in cur.fetchall():
        print(f"  {row[0] or 'unknown':20} {row[1]}")

    # Show breakdown by state
    cur.execute("""
        SELECT state, count(*)
        FROM fleet.leie_exclusions
        WHERE state IS NOT NULL AND state != ''
        GROUP BY state
        ORDER BY count(*) DESC
        LIMIT 10
    """)
    print("\nTop 10 states:")
    for row in cur.fetchall():
        print(f"  {row[0]:5} {row[1]}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
