#!/usr/bin/env python3
"""Load SAM.gov entity data into fleet.sam_entities table.

Uses the SAM.gov Entity Management API (requires free API key).
Downloads in pages of 1000 and upserts into PostgreSQL.

Usage:
    python scripts/load_sam.py                    # Load all active entities
    python scripts/load_sam.py --state MA         # Load one state
    python scripts/load_sam.py --limit 5000       # Load limited count
    python scripts/load_sam.py --state MA --limit 100  # Test run

Requires SAM_GOV_API_KEY in .env or environment.
Get your free API key at: https://sam.gov (account profile > API Key)
"""

import os
import sys
import time
import json
from pathlib import Path

import httpx
import psycopg2

# Load .env
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

SAM_API_KEY = os.getenv("SAM_GOV_API_KEY", "")
SAM_API_BASE = "https://api.sam.gov/entity-information/v3/entities"

DB_PARAMS = {
    "host": "/var/run/postgresql",
    "dbname": "neprovenance",
    "user": "mluekens",
}

INSERT_SQL = """
INSERT INTO fleet.sam_entities
    (uei, legal_name, dba_name, physical_address, physical_city,
     physical_state, physical_zip, entity_type, registration_status,
     registration_date, expiration_date, business_types, naics_codes,
     cage_code, sam_extract_code, certifications)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (uei) DO UPDATE SET
    legal_name = EXCLUDED.legal_name,
    dba_name = EXCLUDED.dba_name,
    physical_address = EXCLUDED.physical_address,
    physical_city = EXCLUDED.physical_city,
    physical_state = EXCLUDED.physical_state,
    physical_zip = EXCLUDED.physical_zip,
    entity_type = EXCLUDED.entity_type,
    registration_status = EXCLUDED.registration_status,
    registration_date = EXCLUDED.registration_date,
    expiration_date = EXCLUDED.expiration_date,
    business_types = EXCLUDED.business_types,
    naics_codes = EXCLUDED.naics_codes,
    cage_code = EXCLUDED.cage_code,
    sam_extract_code = EXCLUDED.sam_extract_code,
    certifications = EXCLUDED.certifications,
    loaded_at = NOW()
"""


def parse_entity(entity: dict) -> tuple:
    """Extract fields from a SAM.gov API entity response."""
    reg = entity.get("entityRegistration", {})
    core = entity.get("coreData", {})
    phys_addr = core.get("physicalAddress", {})
    assertions = entity.get("assertions", {})

    # Business types (SBA certifications etc.)
    business_types = []
    for bt in core.get("businessTypes", {}).get("businessTypeList", []):
        code = bt.get("businessTypeCode", "")
        if code:
            business_types.append(code)

    # NAICS codes
    naics = []
    for n in core.get("naicsCodesList", []):
        code = n.get("naicsCode", "")
        if code:
            naics.append(code)

    # Certifications (HUBZone, 8(a), WOSB, etc.)
    certs = {}
    cert_data = assertions.get("sbaBusinessTypeList", [])
    for cert in cert_data:
        cert_type = cert.get("sbaBusinessTypeCode", "")
        if cert_type:
            certs[cert_type] = {
                "description": cert.get("sbaBusinessTypeDesc", ""),
                "expiration": cert.get("expirationDate"),
            }

    return (
        reg.get("ueiSAM"),
        reg.get("legalBusinessName"),
        reg.get("dbaName"),
        f"{phys_addr.get('addressLine1', '')} {phys_addr.get('addressLine2', '')}".strip(),
        phys_addr.get("city"),
        phys_addr.get("stateOrProvinceCode"),
        phys_addr.get("zipCode"),
        reg.get("entityStructureDesc"),
        reg.get("registrationStatus"),
        reg.get("registrationDate"),
        reg.get("registrationExpirationDate"),
        business_types or None,
        naics or None,
        reg.get("cageCode"),
        reg.get("samExtractCode"),
        json.dumps(certs) if certs else None,
    )


def main():
    if not SAM_API_KEY:
        print("ERROR: SAM_GOV_API_KEY not set.")
        print("Get your free API key at: https://sam.gov (account profile > API Key)")
        print("Add to .env: SAM_GOV_API_KEY=your_key_here")
        sys.exit(1)

    # Parse args
    state_filter = None
    limit = None

    args = sys.argv[1:]
    if "--state" in args:
        idx = args.index("--state")
        state_filter = args[idx + 1].upper()
        print(f"Filtering to state: {state_filter}")
    if "--limit" in args:
        idx = args.index("--limit")
        limit = int(args[idx + 1])
        print(f"Limiting to {limit} entities")

    conn = psycopg2.connect(**DB_PARAMS)
    conn.autocommit = False
    cur = conn.cursor()

    page = 0
    page_size = 1000
    total_loaded = 0
    start = time.time()

    print("Fetching from SAM.gov API...")

    while True:
        params = {
            "api_key": SAM_API_KEY,
            "registrationStatus": "A",  # Active only
            "page": page,
            "size": page_size,
        }
        if state_filter:
            params["physicalAddressStateCode"] = state_filter

        resp = httpx.get(SAM_API_BASE, params=params, timeout=30.0)

        if resp.status_code == 403:
            print("ERROR: API key rejected. Check your SAM_GOV_API_KEY.")
            sys.exit(1)

        resp.raise_for_status()
        data = resp.json()

        entities = data.get("entityData", [])
        if not entities:
            break

        batch = [parse_entity(e) for e in entities]
        cur.executemany(INSERT_SQL, batch)
        conn.commit()

        total_loaded += len(batch)
        elapsed = time.time() - start
        total_records = data.get("totalRecords", "?")
        print(f"  Page {page}: {total_loaded:,} / {total_records} loaded ({total_loaded/elapsed:,.0f}/sec)", end="\r")

        page += 1

        if limit and total_loaded >= limit:
            break

        # Rate limit: SAM.gov allows ~1 req/sec
        time.sleep(1.0)

    elapsed = time.time() - start
    print(f"\nDone: {total_loaded:,} entities loaded in {elapsed:.1f}s")

    cur.execute("SELECT count(*) FROM fleet.sam_entities")
    print(f"Total in fleet.sam_entities: {cur.fetchone()[0]:,}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
