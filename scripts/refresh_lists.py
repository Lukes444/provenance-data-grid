#!/usr/bin/env python3
"""Refresh the screening lists from the official sources. Runs on the server.

  OFAC  sdn.csv + alt.csv (SDN list and its aliases) and the Consolidated
        (non-SDN) list cons_prim.csv + cons_alt.csv, from treasury.gov, into
        fleet.ofac_sdn. Row ids:
          "<ent>"                 SDN entry
          "<ent>:aka:<alt>"       SDN alias (sdn_name is the alias)
          "cons:<ent>"            non-SDN entry
          "cons:<ent>:aka:<alt>"  non-SDN alias
  CSL   the trade.gov Consolidated Screening List bulk file, for the lists that
        are not Treasury's (BIS Entity List, Denied Persons, Unverified, Military
        End User; State ITAR debarred and nonproliferation), into the same table:
          "csl:<id>"              entry (title = the list's full name)
          "csl:<id>:aka:<n>"      alias
        Treasury lists in the CSL are skipped: they come from OFAC directly.
  UK    the UK Sanctions List (FCDO, Open Government Licence v3.0):
          "uk:<Unique ID>"        entry (title = "UK Sanctions List")
          "uk:<Unique ID>:aka:<n>" alias or name variation
  LEIE  UPDATED.csv from oig.hhs.gov into fleet.leie_exclusions.

Each list is swapped in one transaction (readers see the old rows until the
commit), only after sanity checks pass, and only if the source file changed
since the last load (HTTP Last-Modified), unless --force.
Writes data/source_freshness.json, which the API reports as list_as_of.

Usage (from /main/fleet): .venv/bin/python scripts/refresh_lists.py [--force] [ofac] [csl] [uk] [leie]
"""

import csv
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psycopg2
from psycopg2.extras import execute_values

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.config import settings  # noqa: E402

FRESHNESS = ROOT / "data" / "source_freshness.json"
OFAC = "https://www.treasury.gov/ofac/downloads"
OFAC_FILES = {"sdn": f"{OFAC}/sdn.csv", "alt": f"{OFAC}/alt.csv",
              "cons_prim": f"{OFAC}/consolidated/cons_prim.csv",
              "cons_alt": f"{OFAC}/consolidated/cons_alt.csv"}
LEIE_URL = "https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv"
UK_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"
CSL_URL = "https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.json"
CSL_PROGRAM = {"Entity List": "BIS-EL", "Denied Persons": "BIS-DPL", "Unverified List": "BIS-UVL",
               "Military End User": "BIS-MEU", "ITAR Debarred": "DDTC-ITAR", "Nonproliferation": "ISN-ACN"}


def _null(v: str) -> str:
    v = (v or "").strip()
    return "" if v == "-0-" else v


def _get(url: str) -> tuple[str, str]:
    r = httpx.get(url, timeout=120, follow_redirects=True,
                  headers={"User-Agent": "pdg-list-refresh"})
    r.raise_for_status()
    return r.content.decode("utf-8", errors="replace"), r.headers.get("last-modified", "")


def _rows(text: str):
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0].strip() or not row[0].strip().isdigit():
            continue  # skips the trailing control line and any header
        yield row


def _db():
    kw = {"host": settings.fleet_db_host, "dbname": settings.fleet_db_name,
          "user": settings.fleet_db_user}
    if settings.fleet_db_password:
        kw["password"] = settings.fleet_db_password
    return psycopg2.connect(**kw)


def _load_freshness() -> dict:
    try:
        return json.loads(FRESHNESS.read_text())
    except Exception:
        return {}


def _save_freshness(d: dict) -> None:
    FRESHNESS.parent.mkdir(parents=True, exist_ok=True)
    tmp = FRESHNESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2))
    os.replace(tmp, FRESHNESS)


def refresh_ofac(force: bool, fresh: dict) -> str:
    texts, mods = {}, {}
    for k, url in OFAC_FILES.items():
        texts[k], mods[k] = _get(url)
    if not force and fresh.get("ofac", {}).get("source_last_modified") == mods["sdn"] \
            and fresh.get("ofac", {}).get("cons_last_modified") == mods["cons_prim"]:
        return "ofac: unchanged"

    out, primary = [], {}
    for prefix, prim_key, alt_key in (("", "sdn", "alt"), ("cons:", "cons_prim", "cons_alt")):
        for r in _rows(texts[prim_key]):
            r = (r + [""] * 12)[:12]
            ent = prefix + r[0].strip()
            vals = [ent] + [_null(x) for x in r[1:12]]
            primary[ent] = vals
            out.append(tuple(vals))
        for r in _rows(texts[alt_key]):
            r = (r + [""] * 5)[:5]
            ent = prefix + r[0].strip()
            p = primary.get(ent)
            name = _null(r[3])
            if not p or not name:
                continue
            # alias row: alias name, primary's type/program/remarks
            out.append((f"{ent}:aka:{r[1].strip()}", name, p[2], p[3], p[4], "", "", "", "", "", "",
                        f"{_null(r[2]) or 'a.k.a.'} of {p[1]}"))
    n_sdn = sum(1 for e in primary if not e.startswith("cons:"))
    n_cons = len(primary) - n_sdn
    n_alias = len(out) - len(primary)

    conn = _db()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM fleet.ofac_sdn WHERE ent_num NOT LIKE '%:%'")
    current_sdn = cur.fetchone()[0]
    if n_sdn < 15000 or n_sdn < 0.97 * current_sdn:
        conn.close()
        raise SystemExit(f"ofac: refusing to load {n_sdn} SDN entries (now {current_sdn})")
    cur.execute("DELETE FROM fleet.ofac_sdn WHERE ent_num NOT LIKE 'csl:%' AND ent_num NOT LIKE 'uk:%'")
    execute_values(cur, """INSERT INTO fleet.ofac_sdn (ent_num, sdn_name, sdn_type, program, title,
        call_sign, vessel_type, tonnage, grt, vessel_flag, vessel_owner, remarks) VALUES %s""",
        out, page_size=2000)
    conn.commit()
    conn.close()
    fresh["ofac"] = {"source": "U.S. Treasury OFAC: SDN list and Consolidated (non-SDN) list, with aliases",
                     "source_last_modified": mods["sdn"], "cons_last_modified": mods["cons_prim"],
                     "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "sdn_entries": n_sdn, "non_sdn_entries": n_cons, "aliases": n_alias}
    return f"ofac: loaded {n_sdn} SDN, {n_cons} non-SDN, {n_alias} aliases (was {current_sdn} SDN)"


def refresh_csl(force: bool, fresh: dict) -> str:
    r = httpx.get(CSL_URL, timeout=300, follow_redirects=True, headers={"User-Agent": "pdg-list-refresh"})
    r.raise_for_status()
    d = r.json()
    used = {u["source"]: u.get("source_last_updated") for u in d.get("sources_used", [])}
    stamp = json.dumps(sorted(used.items()))
    if not force and fresh.get("csl", {}).get("stamp") == stamp:
        return "csl: unchanged"
    out, per_list = [], {}
    for e in d["results"]:
        src = e.get("source") or ""
        prog = next((v for k, v in CSL_PROGRAM.items() if k in src), None)
        if not prog or not (e.get("name") or "").strip():
            continue
        ent = f"csl:{e['id']}"
        typ = (e.get("type") or "").lower()
        remarks = "; ".join(x for x in [e.get("remarks") or "", e.get("license_policy") or "",
                                         f"FR {e['federal_register_notice']}" if e.get("federal_register_notice") else "",
                                         f"listed {e['start_date']}" if e.get("start_date") else ""] if x)
        out.append((ent, e["name"].strip(), typ, prog, src, "", "", "", "", "", "", remarks[:2000]))
        for i, alt in enumerate(e.get("alt_names") or []):
            if alt and alt.strip():
                out.append((f"{ent}:aka:{i}", alt.strip(), typ, prog, src, "", "", "", "", "", "",
                            f"a.k.a. of {e['name'].strip()}"))
        per_list[src] = per_list.get(src, 0) + 1
    n = sum(per_list.values())
    conn = _db()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM fleet.ofac_sdn WHERE ent_num LIKE 'csl:%' AND ent_num NOT LIKE '%:aka:%'")
    current = cur.fetchone()[0]
    if n < 5000 or n < 0.9 * current:
        conn.close()
        raise SystemExit(f"csl: refusing to load {n} entries (now {current})")
    cur.execute("DELETE FROM fleet.ofac_sdn WHERE ent_num LIKE 'csl:%'")
    execute_values(cur, """INSERT INTO fleet.ofac_sdn (ent_num, sdn_name, sdn_type, program, title,
        call_sign, vessel_type, tonnage, grt, vessel_flag, vessel_owner, remarks) VALUES %s""",
        out, page_size=2000)
    conn.commit()
    conn.close()
    fresh["csl"] = {"source": "trade.gov Consolidated Screening List (non-Treasury lists)",
                    "stamp": stamp,
                    "source_last_updated": {k: v for k, v in used.items() if any(p in k for p in CSL_PROGRAM)},
                    "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "entries": per_list, "aliases": len(out) - n}
    return f"csl: loaded {n} entries from {len(per_list)} lists, {len(out) - n} aliases (was {current})"


def refresh_uk(force: bool, fresh: dict) -> str:
    text, mod = _get(UK_URL)
    first, _, body = text.partition("\n")
    report_date = first.replace("Report Date:", "").strip().strip(",")
    if not force and fresh.get("uk", {}).get("report_date") == report_date:
        return "uk: unchanged"
    entries = {}
    for row in csv.DictReader(io.StringIO(body)):
        uid = (row.get("Unique ID") or "").strip()
        name = " ".join(x.strip() for x in [row.get(f"Name {i}") or "" for i in (1, 2, 3, 4, 5, 6)] if x.strip())
        if not uid or not name:
            continue
        e = entries.setdefault(uid, {"primary": None, "names": [], "type": "", "regime": "", "designated": ""})
        e["type"] = e["type"] or (row.get("Designation Type") or "").strip().lower()
        e["regime"] = e["regime"] or (row.get("Regime Name") or "").strip()
        e["designated"] = e["designated"] or (row.get("Date Designated") or "").strip()
        if (row.get("Name type") or "").strip().lower() == "primary name" and not e["primary"]:
            e["primary"] = name
        if name not in e["names"]:
            e["names"].append(name)
    out = []
    for uid, e in entries.items():
        primary = e["primary"] or e["names"][0]
        remarks = "; ".join(x for x in [e["regime"], f"designated {e['designated']}" if e["designated"] else ""] if x)
        out.append((f"uk:{uid}", primary, e["type"], e["regime"][:200], "UK Sanctions List", "", "", "", "", "", "", remarks))
        for i, n in enumerate(x for x in e["names"] if x != primary):
            out.append((f"uk:{uid}:aka:{i}", n, e["type"], e["regime"][:200], "UK Sanctions List", "", "", "", "", "",
                        "", f"name variation of {primary}"))
    n = len(entries)
    conn = _db()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM fleet.ofac_sdn WHERE ent_num LIKE 'uk:%' AND ent_num NOT LIKE '%:aka:%'")
    current = cur.fetchone()[0]
    if n < 4000 or n < 0.9 * current:
        conn.close()
        raise SystemExit(f"uk: refusing to load {n} entries (now {current})")
    cur.execute("DELETE FROM fleet.ofac_sdn WHERE ent_num LIKE 'uk:%'")
    execute_values(cur, """INSERT INTO fleet.ofac_sdn (ent_num, sdn_name, sdn_type, program, title,
        call_sign, vessel_type, tonnage, grt, vessel_flag, vessel_owner, remarks) VALUES %s""",
        out, page_size=2000)
    conn.commit()
    conn.close()
    fresh["uk"] = {"source": "UK Sanctions List (FCDO), Open Government Licence v3.0",
                   "report_date": report_date, "source_last_modified": mod,
                   "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "entries": n, "aliases": len(out) - n}
    return f"uk: loaded {n} entries, {len(out) - n} name variations (was {current})"


def refresh_leie(force: bool, fresh: dict) -> str:
    text, mod = _get(LEIE_URL)
    if not force and fresh.get("leie", {}).get("source_last_modified") == mod:
        return "leie: unchanged"
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header or header[0].strip().upper() != "LASTNAME":
        raise SystemExit(f"leie: unexpected header {header[:3] if header else header}")
    rows = [tuple((r + [""] * 18)[:18]) for r in reader if any(x.strip() for x in r)]
    conn = _db()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM fleet.leie_exclusions")
    current = cur.fetchone()[0]
    if len(rows) < 60000 or len(rows) < 0.97 * current:
        conn.close()
        raise SystemExit(f"leie: refusing to load {len(rows)} rows (now {current})")
    cur.execute("DELETE FROM fleet.leie_exclusions")
    execute_values(cur, """INSERT INTO fleet.leie_exclusions (lastname, firstname, midname, busname,
        general, specialty, upin, npi, dob, address, city, state, zip, excltype, excldate, reindate,
        waiverdate, wvrstate) VALUES %s""", rows, page_size=2000)
    conn.commit()
    conn.close()
    latest = max((r[14] for r in rows if r[14].strip().isdigit()), default="")
    fresh["leie"] = {"source": "HHS OIG List of Excluded Individuals/Entities (LEIE), UPDATED.csv",
                     "source_last_modified": mod,
                     "loaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "entries": len(rows), "latest_exclusion_date": latest}
    return f"leie: loaded {len(rows)} (was {current}), latest exclusion {latest}"


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    which = args or ["ofac", "csl", "uk", "leie"]
    fresh = _load_freshness()
    status = 0
    for name in which:
        try:
            msg = {"ofac": refresh_ofac, "csl": refresh_csl, "uk": refresh_uk, "leie": refresh_leie}[name](force, fresh)
            # checked_at: the last successful check against the official source, changed or not.
            # The FCRA employment service refuses to report from a list that hasn't been checked recently.
            fresh.setdefault(name, {})["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            _save_freshness(fresh)
        except SystemExit as e:
            msg, status = str(e), 1
        except Exception as e:
            msg, status = f"{name}: failed: {e}", 1
        print(datetime.now(timezone.utc).isoformat(timespec="seconds"), msg, flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
