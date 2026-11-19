#!/usr/bin/env python3
"""Load OFAC SDN sanctions list into fleet.ofac_sdn table.

Sanctions screening is a high-demand agent service — compliance checks
before payments, vendor onboarding, and KYC workflows all need this.

Usage: python scripts/load_ofac.py
"""

import csv
import psycopg2

SDN_PATH = "/main/Non-NEP-projects/fleet/data/ofac_sdn.csv"
DB_PARAMS = {"host": "/var/run/postgresql", "dbname": "neprovenance", "user": "mluekens"}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fleet.ofac_sdn (
    ent_num TEXT PRIMARY KEY,
    sdn_name TEXT,
    sdn_type TEXT,
    program TEXT,
    title TEXT,
    call_sign TEXT,
    vessel_type TEXT,
    tonnage TEXT,
    grt TEXT,
    vessel_flag TEXT,
    vessel_owner TEXT,
    remarks TEXT,
    loaded_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ofac_name ON fleet.ofac_sdn USING gin (sdn_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_ofac_type ON fleet.ofac_sdn (sdn_type);
"""

INSERT_SQL = """
INSERT INTO fleet.ofac_sdn (ent_num, sdn_name, sdn_type, program, title, call_sign,
                             vessel_type, tonnage, grt, vessel_flag, vessel_owner, remarks)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (ent_num) DO UPDATE SET
    sdn_name = EXCLUDED.sdn_name, sdn_type = EXCLUDED.sdn_type,
    program = EXCLUDED.program, remarks = EXCLUDED.remarks, loaded_at = NOW()
"""

def main():
    conn = psycopg2.connect(**DB_PARAMS)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(CREATE_TABLE)

    count = 0
    with open(SDN_PATH, encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 12:
                row.extend([""] * (12 - len(row)))
            try:
                cur.execute(INSERT_SQL, tuple(row[:12]))
                count += 1
            except Exception:
                continue

    print(f"Loaded {count} OFAC SDN entries")
    cur.execute("SELECT count(*) FROM fleet.ofac_sdn")
    print(f"Total in fleet.ofac_sdn: {cur.fetchone()[0]}")

    # Show breakdown
    cur.execute("SELECT sdn_type, count(*) FROM fleet.ofac_sdn GROUP BY sdn_type ORDER BY count(*) DESC")
    for row in cur.fetchall():
        print(f"  {row[0] or 'unknown':20} {row[1]}")

    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
