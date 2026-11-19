# Fleet Data Sources Research (November 2026)

## State SOS Business Entity APIs

### Tier 1: Free REST/JSON APIs (No Key Required) — BUILD FIRST

| State | Endpoint | Records | Auth | License |
|-------|----------|---------|------|---------|
| New York | `https://data.ny.gov/resource/n9v6-gdp6.json` | ~4.22M | None (app token optional) | NY Open Data |
| Pennsylvania | `https://data.pa.gov/resource/xvd7-5r2c.json` | ~2.31M (officer-level, dedup on filing_number) | None | Public Domain |
| Connecticut | `https://data.ct.gov/resource/n7gp-d28j.json` | ~1.28M | None | Public Domain |
| Colorado | `https://data.colorado.gov/resource/4ykn-tg5h.json` | ~3.06M | None | Public Domain |
| Oregon | `https://data.oregon.gov/resource/tckn-sxa6.json` | ~1.56M (dedup on registry_number) | None | Public record |

All use Socrata SODA API syntax: `$where`, `$q`, `$select`, `$limit` (max 50000), `$offset`.

### Tier 2: Official API (Free Key Required)

| State | Portal | Auth | Notes |
|-------|--------|------|-------|
| California | `https://calico.sos.ca.gov/cbc/v1/api/` | `Ocp-Apim-Subscription-Key` header | Register at calicodev.sos.ca.gov. 150 results/search. |

### Tier 3: No API (scraping or third-party needed) — SKIP FOR NOW

Delaware, Texas ($1/search), Florida (SunbizData $5/1K), Massachusetts, Illinois, Ohio, Georgia, New Jersey, Virginia.

### OpenCorporates — NOT VIABLE for production
Free tier: 50 req/day, 200/month. Paid plans start at GBP 2,250/yr. Use only as fallback enrichment.

---

## Federal Data Sources

### SAM.gov Entity Data
- **API:** `https://api.sam.gov/entity-information/v3/entities` (requires free API key from sam.gov account)
- **Bulk:** Pipe-delimited files via SFTP (requires system account) or API extract with `format=csv`
- **Records:** ~876,000 active entities
- **Update:** Daily and monthly extracts
- **Key fields:** UEI, legal name, DBA, address, NAICS, business types (HUBZone, 8(a), WOSB), registration status, CAGE code
- **Mike action:** Register at sam.gov, get API key from account profile

### NPPES (Healthcare Provider NPI Data)
- **Bulk download:** `https://download.cms.gov/nppes/NPI_Files.html`
- **Size:** 1,079 MB zipped (monthly full), ~6 MB weekly incremental
- **Format:** Pipe-delimited CSV, 300+ columns
- **API:** `https://npiregistry.cms.hhs.gov/api/?version=2.1` (free, no key, supports wildcard)
- **Key fields:** NPI, entity type, name, practice address, taxonomy/specialty, enumeration date
- **No registration needed** for bulk download or API

### SEC EDGAR
- **API:** Multiple endpoints, no key needed, must include User-Agent header
- **Rate limit:** 10 req/sec
- **Key endpoints:**
  - Company tickers: `https://www.sec.gov/files/company_tickers.json` (~10,400 entities)
  - Submissions: `https://data.sec.gov/submissions/CIK{cik10}.json`
  - Company facts (XBRL): `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json`
  - Full-text search: `https://efts.sec.gov/LATEST/search-index?q={query}`

### CMS Provider Enrollment (Medicare Suppliers)
- **Download:** `https://data.cms.gov/provider-characteristics/medicare-provider-supplier-enrollment/`
- **Format:** CSV, quarterly snapshots
- **Key fields:** NPI, provider type, enrollment type, practice address, enrollment status
- **No registration needed**

---

## Market Data APIs

### CoinGecko
- **Free tier:** 100 calls/min, 10,000/month (requires free API key since May 2026)
- **Keyless public API:** 5-15 calls/min (throttled), no monthly cap published
- **Base URL:** `https://api.coingecko.com/api/v3`
- **Mike action:** Register for free Demo API key at coingecko.com (not blocking — keyless works)

### Open-Meteo (Weather)
- **No key needed.** No sign-up.
- **Limits:** <10,000/day, <5,000/hr, <600/min (non-commercial free)
- **Base URL:** `https://api.open-meteo.com/v1/`

### Weather.gov (US NWS)
- **No key needed.** Must include User-Agent header.
- **Limits:** ~5,000 req/hr
- **Pattern:** Two-step — `/points/{lat},{lon}` first, then `/gridpoints/{office}/{x},{y}/forecast`

### Brave Search
- **Changed Feb 2026:** Old free tier eliminated. Now $5/month free credit (~1,000 queries)
- **API key required.** Credit card on file required.
- **Mike action:** Sign up at api.search.brave.com

---

## Other Utilities

### Census Geocoder (Address Standardization)
- **No key needed.** Free.
- **Single:** `https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?address={addr}&benchmark=Public_AR_Current&format=json`
- **Batch:** POST to `/geocoder/locations/addressbatch` (max 10,000 records, 5 MB)
- **Returns:** Standardized address, lat/lon, Tiger Line ID, census tract/block

### News Sources (Free Tiers)
- **GDELT:** Fully free, no key, no account, commercial OK. Global news in 100+ languages.
- **Google News RSS:** Free, no rate limit published. Headlines + links only.
- **NewsData.io:** 200 req/day free, commercial OK.
- **NewsAPI.org:** 100 req/day, dev only (NOT for production).

---

## Updated Owner Setup Items

Add to OWNER_SETUP_GUIDE.md:
- SAM.gov account + API key (free)
- California CALICO API key (free, register at calicodev.sos.ca.gov)
- CoinGecko Demo API key (free, optional — keyless still works)
