#!/usr/bin/env python3
"""Load NPPES data into fleet.nppes_providers table.

Streams from the zip file and only extracts the columns we need.
The full file is 11.7 GB uncompressed with 330 columns — we keep ~15.

Usage:
    python scripts/load_nppes.py [--limit N]
"""

import csv
import sys
import time
import zipfile
from pathlib import Path

import psycopg2

FLEET_ROOT = Path(__file__).parent.parent
ZIP_PATH = FLEET_ROOT / "data" / "NPPES_November_2026_V2.zip"

DB_PARAMS = {
    "host": "/var/run/postgresql",
    "dbname": "neprovenance",
    "user": "mluekens",
}

# Columns we extract (by their CSV header name)
COLUMNS_WANTED = {
    "NPI": "npi",
    "Entity Type Code": "entity_type",  # 1=Individual, 2=Organization
    "Provider Organization Name (Legal Business Name)": "org_name",
    "Provider Last Name (Legal Name)": "last_name",
    "Provider First Name": "first_name",
    "Provider First Line Business Practice Location Address": "practice_address_1",
    "Provider Second Line Business Practice Location Address": "practice_address_2",
    "Provider Business Practice Location Address City Name": "practice_city",
    "Provider Business Practice Location Address State Name": "practice_state",
    "Provider Business Practice Location Address Postal Code": "practice_zip",
    "Provider Enumeration Date": "enumeration_date",
    "Last Update Date": "last_update",
    "NPI Deactivation Date": "deactivation_date",
    "Healthcare Provider Taxonomy Code_1": "taxonomy_code",
    "Provider Gender Code": "gender",
}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fleet.nppes_providers (
    npi TEXT PRIMARY KEY,
    entity_type TEXT,
    org_name TEXT,
    last_name TEXT,
    first_name TEXT,
    practice_address_1 TEXT,
    practice_address_2 TEXT,
    practice_city TEXT,
    practice_state TEXT,
    practice_zip TEXT,
    enumeration_date TEXT,
    last_update TEXT,
    deactivation_date TEXT,
    taxonomy_code TEXT,
    gender TEXT,
    loaded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_nppes_org_name ON fleet.nppes_providers
    USING gin (org_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_nppes_last_name ON fleet.nppes_providers
    USING gin (last_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_nppes_state ON fleet.nppes_providers (practice_state);
CREATE INDEX IF NOT EXISTS idx_nppes_city_state ON fleet.nppes_providers (practice_state, practice_city);
CREATE INDEX IF NOT EXISTS idx_nppes_zip ON fleet.nppes_providers (practice_zip);
CREATE INDEX IF NOT EXISTS idx_nppes_taxonomy ON fleet.nppes_providers (taxonomy_code);
"""

INSERT_SQL = """
INSERT INTO fleet.nppes_providers
    (npi, entity_type, org_name, last_name, first_name,
     practice_address_1, practice_address_2, practice_city, practice_state, practice_zip,
     enumeration_date, last_update, deactivation_date, taxonomy_code, gender)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (npi) DO UPDATE SET
    entity_type = EXCLUDED.entity_type,
    org_name = EXCLUDED.org_name,
    last_name = EXCLUDED.last_name,
    first_name = EXCLUDED.first_name,
    practice_address_1 = EXCLUDED.practice_address_1,
    practice_address_2 = EXCLUDED.practice_address_2,
    practice_city = EXCLUDED.practice_city,
    practice_state = EXCLUDED.practice_state,
    practice_zip = EXCLUDED.practice_zip,
    enumeration_date = EXCLUDED.enumeration_date,
    last_update = EXCLUDED.last_update,
    deactivation_date = EXCLUDED.deactivation_date,
    taxonomy_code = EXCLUDED.taxonomy_code,
    gender = EXCLUDED.gender,
    loaded_at = NOW()
"""


def main():
    limit = None
    if "--limit" in sys.argv:
        idx = sys.argv.index("--limit")
        limit = int(sys.argv[idx + 1])
        print(f"Limiting to {limit} rows")

    if not ZIP_PATH.exists():
        print(f"ERROR: NPPES zip not found at {ZIP_PATH}")
        sys.exit(1)

    conn = psycopg2.connect(**DB_PARAMS)
    conn.autocommit = False
    cur = conn.cursor()

    # Create table
    print("Creating table...")
    cur.execute(CREATE_TABLE)
    conn.commit()

    # Find the main data file in the zip
    print(f"Opening {ZIP_PATH}...")
    with zipfile.ZipFile(ZIP_PATH) as zf:
        data_file = None
        for name in zf.namelist():
            if name.startswith("npidata_pfile_") and not name.endswith("fileheader.csv"):
                data_file = name
                break

        if not data_file:
            print("ERROR: Could not find npidata file in zip")
            sys.exit(1)

        print(f"Streaming from {data_file}...")

        with zf.open(data_file) as f:
            import io
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8"))

            batch = []
            batch_size = 5000
            count = 0
            start = time.time()

            for row in reader:
                values = tuple(
                    (row.get(csv_col, "") or "").strip() or None
                    for csv_col, _ in COLUMNS_WANTED.items()
                )
                batch.append(values)

                if len(batch) >= batch_size:
                    cur.executemany(INSERT_SQL, batch)
                    conn.commit()
                    count += len(batch)
                    elapsed = time.time() - start
                    rate = count / elapsed if elapsed > 0 else 0
                    print(f"  {count:,} rows loaded ({rate:,.0f}/sec)", end="\r")
                    batch = []

                    if limit and count >= limit:
                        break

            # Final batch
            if batch:
                cur.executemany(INSERT_SQL, batch)
                conn.commit()
                count += len(batch)

    elapsed = time.time() - start
    print(f"\nDone: {count:,} rows loaded in {elapsed:.1f}s ({count/elapsed:,.0f}/sec)")

    # Count
    cur.execute("SELECT count(*) FROM fleet.nppes_providers")
    total = cur.fetchone()[0]
    print(f"Total rows in fleet.nppes_providers: {total:,}")

    cur.execute("SELECT count(DISTINCT practice_state) FROM fleet.nppes_providers WHERE practice_state IS NOT NULL")
    states = cur.fetchone()[0]
    print(f"States covered: {states}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
