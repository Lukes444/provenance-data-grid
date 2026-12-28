#!/usr/bin/env python3
"""Fleet uptime monitor. Checks all endpoints every 60 seconds.

Run with: python scripts/health_monitor.py
Or add to cron: */1 * * * * cd /main/Non-NEP-projects/fleet && .venv/bin/python scripts/health_monitor.py --once

Logs failures to fleet.uptime_log and prints alerts to stdout.
"""

import os
import sys
import time
import json
from datetime import datetime, timezone

import httpx
import psycopg2
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

FLEET_BASE = "http://127.0.0.1:8402"
CHECK_INTERVAL = 60  # seconds

# Endpoints to monitor with expected behavior
CHECKS = [
    {"path": "/health", "expect_status": 200},
    {"path": "/price/crypto/btc", "expect_status": 402},
    {"path": "/price/stock/AAPL", "expect_status": 402},
    {"path": "/weather/42.36,-71.06", "expect_status": 402},
    {"path": "/web/extract?url=https://example.com", "expect_status": 402},
    {"path": "/entity/search?name=Apple&state=NY", "expect_status": 402},
    {"path": "/sanctions/screen?name=test&subject=organization", "expect_status": 402},
    {"path": "/market/search?q=bitcoin", "expect_status": 402},
]

DB_PARAMS = {
    "host": os.getenv("FLEET_DB_HOST", "/var/run/postgresql"),
    "dbname": os.getenv("FLEET_DB_NAME", "neprovenance"),
    "user": os.getenv("FLEET_DB_USER", "mluekens"),
}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fleet.uptime_log (
    id BIGSERIAL PRIMARY KEY,
    endpoint TEXT NOT NULL,
    status_code INTEGER,
    response_ms NUMERIC(10,1),
    passed BOOLEAN NOT NULL,
    error TEXT,
    checked_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_uptime_checked ON fleet.uptime_log (checked_at);
"""


def check_field(data: dict, field_path: str) -> bool:
    """Check if a nested field exists and is not None."""
    parts = field_path.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return False
    return current is not None


def run_checks():
    results = []

    # app.py MONITOR_UA: marks these calls internal so they never count as traffic.
    with httpx.Client(timeout=15.0, headers={"User-Agent": "pdg-health-monitor/1.0"}) as client:
        for check in CHECKS:
            path = check["path"]
            start = time.perf_counter()
            passed = False
            error = None
            status_code = None

            try:
                resp = client.get(f"{FLEET_BASE}{path}")
                status_code = resp.status_code
                elapsed_ms = (time.perf_counter() - start) * 1000

                if status_code != check.get("expect_status", 200):
                    error = f"Expected {check['expect_status']}, got {status_code}"
                elif "expect_field" in check:
                    data = resp.json()
                    if not check_field(data, check["expect_field"]):
                        error = f"Missing field: {check['expect_field']}"
                    else:
                        passed = True
                else:
                    passed = True

            except httpx.ConnectError:
                elapsed_ms = (time.perf_counter() - start) * 1000
                error = "Connection refused — is Fleet running?"
            except Exception as e:
                elapsed_ms = (time.perf_counter() - start) * 1000
                error = str(e)

            results.append({
                "endpoint": path.split("?")[0],
                "status_code": status_code,
                "response_ms": round(elapsed_ms, 1),
                "passed": passed,
                "error": error,
            })

    return results


def log_results(results: list):
    try:
        conn = psycopg2.connect(**DB_PARAMS)
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(CREATE_TABLE)

        for r in results:
            cur.execute(
                "INSERT INTO fleet.uptime_log (endpoint, status_code, response_ms, passed, error) VALUES (%s, %s, %s, %s, %s)",
                (r["endpoint"], r["status_code"], r["response_ms"], r["passed"], r["error"]),
            )

        cur.close()
        conn.close()
    except Exception as e:
        print(f"  [warn] Could not log to DB: {e}")


def print_results(results: list):
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
    failures = [r for r in results if not r["passed"]]

    if not failures:
        print(f"[{now}] All {len(results)} checks passed")
    else:
        print(f"[{now}] {len(failures)}/{len(results)} FAILED:")
        for r in failures:
            print(f"  FAIL {r['endpoint']}: {r['error']} ({r['response_ms']}ms)")


def main():
    once = "--once" in sys.argv

    if once:
        results = run_checks()
        print_results(results)
        log_results(results)
        return

    print(f"Fleet health monitor started (checking every {CHECK_INTERVAL}s)")
    print(f"Target: {FLEET_BASE}")
    print(f"Endpoints: {len(CHECKS)}")
    print()

    while True:
        results = run_checks()
        print_results(results)
        log_results(results)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
