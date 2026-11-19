#!/usr/bin/env python3
"""Load SEC company tickers into fleet.sec_companies table.

Downloads the company_tickers.json file from SEC EDGAR and loads ~10,400
exchange-listed companies into PostgreSQL for instant lookups.

Usage: python scripts/load_sec_tickers.py
"""

import json
import psycopg2

DATA_PATH = "/main/Non-NEP-projects/fleet/data/sec_company_tickers.json"
DB_PARAMS = {"host": "/var/run/postgresql", "dbname": "neprovenance", "user": "mluekens"}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fleet.sec_companies (
    cik TEXT PRIMARY KEY,
    ticker TEXT,
    company_name TEXT NOT NULL,
    loaded_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_sec_ticker ON fleet.sec_companies (ticker);
CREATE INDEX IF NOT EXISTS idx_sec_name ON fleet.sec_companies USING gin (company_name gin_trgm_ops);
"""

INSERT_SQL = """
INSERT INTO fleet.sec_companies (cik, ticker, company_name)
VALUES (%s, %s, %s)
ON CONFLICT (cik) DO UPDATE SET ticker = EXCLUDED.ticker, company_name = EXCLUDED.company_name, loaded_at = NOW()
"""

def main():
    with open(DATA_PATH) as f:
        data = json.load(f)

    conn = psycopg2.connect(**DB_PARAMS)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(CREATE_TABLE)

    batch = []
    for entry in data.values():
        batch.append((str(entry["cik_str"]).zfill(10), entry.get("ticker"), entry["title"]))

    cur.executemany(INSERT_SQL, batch)
    print(f"Loaded {len(batch)} SEC companies")

    cur.execute("SELECT count(*) FROM fleet.sec_companies")
    print(f"Total in fleet.sec_companies: {cur.fetchone()[0]}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
