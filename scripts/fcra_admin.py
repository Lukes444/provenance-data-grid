#!/usr/bin/env python3
"""Admin for the FCRA employment-screening service (run on OVH from /main/fleet).

    .venv/bin/python scripts/fcra_admin.py accounts [pending|active|suspended|rejected]
    .venv/bin/python scripts/fcra_admin.py approve ACCOUNT_ID "how verified"     # a note is required
    .venv/bin/python scripts/fcra_admin.py reject ACCOUNT_ID "why"
    .venv/bin/python scripts/fcra_admin.py suspend ACCOUNT_ID "why"
    .venv/bin/python scripts/fcra_admin.py find LAST_NAME YYYY-MM-DD [FIRST_NAME]   # every report on a person (found by DOB, names compared)
    .venv/bin/python scripts/fcra_admin.py report REPORT_ID                         # one report in full, with record keys
    .venv/bin/python scripts/fcra_admin.py suppress FIRST LAST YYYY-MM-DD RECORD_KEY "why"   # deleted record never reported again for this person
    .venv/bin/python scripts/fcra_admin.py suppressions                             # every suppression, decrypted
    .venv/bin/python scripts/fcra_admin.py statement FIRST LAST YYYY-MM-DD "text"   # consumer's statement of dispute, carried on later reports
    .venv/bin/python scripts/fcra_admin.py recert-due                               # accounts whose certifications are over 11 months old
    .venv/bin/python scripts/fcra_admin.py log-request disclosure|dispute "Full Name" YYYY-MM-DD "contact" "details" [received ISO time]
    .venv/bin/python scripts/fcra_admin.py requests [--all]                 # open requests, soonest due first
    .venv/bin/python scripts/fcra_admin.py close REQUEST_ID "outcome"
    .venv/bin/python scripts/fcra_admin.py purge                            # delete reports older than 5 years (cron)

Dispute steps are in ops/FCRA-RUNBOOK.md. Requests arrive by email
(support@neprovenance.com, subject "FCRA request") or mail; log each one the day it
arrives so the 21-day due date is right.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
from core import fcra_store as fs  # noqa: E402


def _dob(v: str) -> str:
    """Exactly YYYY-MM-DD, as the service stores it (suppressions and statements are keyed by it)."""
    import re
    from datetime import date
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        raise SystemExit(f"date of birth must be YYYY-MM-DD, got {v!r}")
    return date.fromisoformat(v.strip()).isoformat()


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd == "accounts":
        for a in fs.list_accounts(args[0] if args else None):
            v = json.loads(a["verification"] or "{}")
            print(f"{a['id']}  {a['status']:<9} {a['business_name']}  NPI {a['org_npi']}  {a['address']}, {a['city']}, "
                  f"{a['state']} {a['zip']}  {a['contact_name']} <{a['contact_email']}> {a['phone']}  created "
                  f"{a['created_at']}  certified {a.get('certified_at')}")
            if v.get("problems"):
                print("    problems:", "; ".join(v["problems"]))
            if v.get("nppes_name"):
                print(f"    NPPES: {v['nppes_name']} ({v.get('nppes_state')}), name score {v.get('name_score')}")
    elif cmd in ("approve", "reject", "suspend") and len(args) < 2:
        print(f"{cmd} needs ACCOUNT_ID and a note (for approve: how you verified the employer)")
        return 1
    elif cmd in ("approve", "reject", "suspend") and args:
        status = {"approve": "active", "reject": "rejected", "suspend": "suspended"}[cmd]
        ok = fs.set_account_status(args[0], status, "Mike", args[1] if len(args) > 1 else "")
        print("done" if ok else "no such account")
    elif cmd == "find" and len(args) in (2, 3):
        reps = fs.find_reports(args[0], _dob(args[1]), args[2] if len(args) > 2 else "")
        print(f"{len(reps)} report(s) on {args[0]} born {args[1]}")
        for r in reps:
            print(f"- {r['created_at']}  {r['id']}  to {r['business_name']} ({r['address']}, {r['city']}, {r['state']} "
                  f"{r['zip']}, {r['acct_phone']})  result {r['result']}")
            for rec in r["report"].get("confirmed_records", []):
                print("    ", json.dumps(rec))
    elif cmd == "report" and len(args) == 1:
        r = fs.get_report(args[0])
        print(json.dumps(r, indent=2, default=str) if r else "no such report")
    elif cmd == "suppress" and len(args) == 5:
        print("suppressed", fs.add_suppression(args[0], args[1], _dob(args[2]), args[3], args[4]))
    elif cmd == "suppressions":
        for x in fs.list_suppressions():
            print(f"{x['id']}  {x['created_at'][:10]}  {x.get('first_name')} {x.get('last_name')}  {x['record_key']}  {x['reason']}")
    elif cmd == "statement" and len(args) == 4:
        print("statement", fs.add_statement(args[0], args[1], _dob(args[2]), args[3]))
    elif cmd == "recert-due":
        from datetime import datetime, timedelta, timezone
        cut = (datetime.now(timezone.utc) - timedelta(days=335)).isoformat()
        for a in fs.list_accounts("active"):
            if (a.get("certified_at") or a["created_at"]) < cut:
                print(f"{a['id']}  {a['business_name']}  <{a['contact_email']}>  certified {a.get('certified_at')}")
    elif cmd == "log-request" and len(args) >= 5:
        kind, name, dob, contact, details = args[:5]
        if kind not in ("disclosure", "dispute"):
            print("kind must be disclosure or dispute")
            return 1
        r = fs.log_request(kind, {"name": name, "dob": _dob(dob), "contact": contact, "details": details},
                           args[5] if len(args) > 5 else None)
        print(f"logged {r['id']} ({kind}), received {r['received_at']}, due {r['due_at']}")
    elif cmd == "requests":
        for r in fs.list_requests(open_only="--all" not in args):
            d = r["details"]
            print(f"{r['id']}  {r['kind']:<10} {r['status']:<6} received {r['received_at'][:10]}  DUE {r['due_at'][:10]}  "
                  f"{d.get('name')} ({d.get('dob')})  {d.get('contact')}")
            print(f"    {d.get('details')}" + (f"  -> {d['outcome']}" if d.get("outcome") else ""))
    elif cmd == "close" and len(args) == 2:
        print("closed" if fs.close_request(args[0], args[1]) else "no such request")
    elif cmd == "purge":
        print(f"deleted {fs.purge_old_reports()} report(s) older than {fs.RETENTION_YEARS} years")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
