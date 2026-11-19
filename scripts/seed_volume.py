#!/usr/bin/env python3
"""Seed initial volume by calling Fleet endpoints.

Run daily to generate consistent call volume, warm caches, and verify
all endpoints are functioning. This creates real usage patterns that
improve our ranking on Agentic.Market.

Usage:
    python scripts/seed_volume.py              # Run all checks
    python scripts/seed_volume.py --brief      # Quick 5-endpoint check

Add to cron for daily seeding:
    0 8 * * * cd /main/Non-NEP-projects/fleet && .venv/bin/python scripts/seed_volume.py >> logs/seed.log 2>&1
"""

import sys
import time
import httpx

FLEET_BASE = "http://127.0.0.1:8402"

# Endpoints to call daily, with sample parameters
DAILY_CALLS = [
    # Market data — warm the most popular caches
    ("/price/crypto/btc", "Bitcoin price"),
    ("/price/crypto/eth", "Ethereum price"),
    ("/price/crypto/sol", "Solana price"),
    ("/price/crypto?limit=20", "Top 20 crypto"),
    ("/price/stock/AAPL", "Apple stock"),
    ("/price/stock/MSFT", "Microsoft stock"),
    ("/price/stock/GOOGL", "Google stock"),

    # Weather — major US cities
    ("/weather/40.71,-74.01", "NYC weather"),
    ("/weather/34.05,-118.24", "LA weather"),
    ("/weather/41.88,-87.63", "Chicago weather"),
    ("/weather-us/42.36,-71.06", "Boston NWS weather"),

    # News
    ("/news/headlines?topic=BUSINESS", "Business headlines"),
    ("/news/headlines?topic=TECHNOLOGY", "Tech headlines"),
    ("/news/trending?limit=5", "Trending news"),

    # Web extract
    ("/web/extract?url=https://example.com", "Example.com extract"),

    # Entity search — test across sources
    ("/entity/search?name=Apple&state=NY", "Apple in NY"),
    ("/entity/search?name=Goldman+Sachs&state=NY", "Goldman Sachs"),

    # Provider search — test local NPPES
    ("/provider/search?name=CVS&state=MA&limit=3", "CVS in MA"),
    ("/provider/search?state=CA&city=Los+Angeles&limit=3", "LA providers"),

    # SEC
    ("/company/320193", "Apple SEC detail"),
    ("/company/320193/financials", "Apple financials"),

    # Sanctions
    ("/sanctions/screen?name=ROSNEFT", "OFAC screening"),

    # Prediction markets
    ("/market/search?q=bitcoin", "BTC prediction markets"),

    # Property (NE Provenance)
    ("/address/lookup?address=1+FEDERAL+ST&state=MA", "Boston property"),

    # Cross-source enrichment
    ("/address/enrich?address=1+Federal+St&city=Boston&state=MA", "Boston enrichment"),

    # System
    ("/health", "Health check"),
    ("/metrics", "Metrics"),
]

BRIEF_CALLS = DAILY_CALLS[:5] + [("/health", "Health")]


def main():
    brief = "--brief" in sys.argv
    calls = BRIEF_CALLS if brief else DAILY_CALLS

    print(f"Fleet volume seeder — {'brief' if brief else 'full'} run ({len(calls)} calls)")
    print(f"Target: {FLEET_BASE}")
    print()

    passed = 0
    failed = 0
    total_ms = 0

    with httpx.Client(timeout=15.0) as client:
        for path, desc in calls:
            start = time.perf_counter()
            try:
                resp = client.get(f"{FLEET_BASE}{path}")
                elapsed_ms = (time.perf_counter() - start) * 1000
                total_ms += elapsed_ms

                if resp.status_code == 200:
                    passed += 1
                    status = "OK"
                else:
                    failed += 1
                    status = f"HTTP {resp.status_code}"

                price = resp.headers.get("X-Fleet-Price-USD", "?")
                print(f"  {'✓' if resp.status_code == 200 else '✗'} {desc:30} {elapsed_ms:6.0f}ms  ${price}")

            except Exception as e:
                elapsed_ms = (time.perf_counter() - start) * 1000
                total_ms += elapsed_ms
                failed += 1
                print(f"  ✗ {desc:30} {elapsed_ms:6.0f}ms  ERROR: {e}")

    print()
    print(f"Results: {passed} passed, {failed} failed, {total_ms:.0f}ms total")

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
