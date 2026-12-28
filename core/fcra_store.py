"""Storage for the FCRA employment-screening service (data/fcra.db, SQLite).

What is kept, and why (see /privacy and docs/research/2026-12-27-fcra-analysis.md):
- accounts: the employer (a business) that may order employment screening
  reports: business name, organization NPI, address, contact, the
  certifications it gave and when, and how it was verified (15 U.S.C. 1681e(a),
  1681b(b)(1)). Business data, not encrypted.
- reports: one row per person screened. The person's identifiers and the
  report are encrypted (Fernet, key FCRA_DATA_KEY in .env). Kept so we can tell
  a person who received a report on them (1681g(a)(3): 2 years for employment)
  and reinvestigate a dispute (1681i). Deleted after RETENTION_YEARS (5, the
  outer FCRA limitation period in 1681p) by scripts/fcra_admin.py purge.
- requests: file-disclosure and dispute requests from consumers, logged by
  scripts/fcra_admin.py, encrypted, with a due date.
"""

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("PDG_FCRA_DB",
                              Path(__file__).resolve().parent.parent / "data" / "fcra.db"))
RETENTION_YEARS = 5
DISPUTE_DAYS = 21  # Maine's 21 days (10 M.R.S. 1310-H(2)) is shorter than the federal 30; used everywhere.

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY, key_hash TEXT UNIQUE NOT NULL, business_name TEXT NOT NULL, org_npi TEXT,
  address TEXT, city TEXT, state TEXT, zip TEXT, contact_name TEXT, contact_email TEXT, phone TEXT,
  status TEXT NOT NULL, verification TEXT, certifications TEXT, created_at TEXT NOT NULL,
  decided_at TEXT, decided_by TEXT, notes TEXT, certified_at TEXT);
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL,
  lookup TEXT NOT NULL, dob_lookup TEXT NOT NULL, consumer_enc BLOB NOT NULL, report_enc BLOB NOT NULL,
  result TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS reports_lookup ON reports(lookup);
CREATE INDEX IF NOT EXISTS reports_dob ON reports(dob_lookup);
CREATE TABLE IF NOT EXISTS suppressions (
  id TEXT PRIMARY KEY, dob_lookup TEXT NOT NULL, record_key TEXT NOT NULL, created_at TEXT NOT NULL, enc BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS supp_dob ON suppressions(dob_lookup);
CREATE TABLE IF NOT EXISTS statements (
  id TEXT PRIMARY KEY, dob_lookup TEXT NOT NULL, created_at TEXT NOT NULL, enc BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS stmt_dob ON statements(dob_lookup);
CREATE INDEX IF NOT EXISTS reports_created ON reports(created_at);
CREATE TABLE IF NOT EXISTS requests (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, received_at TEXT NOT NULL, due_at TEXT NOT NULL,
  status TEXT NOT NULL, enc BLOB NOT NULL, closed_at TEXT);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fernet():
    from cryptography.fernet import Fernet
    key = os.environ.get("FCRA_DATA_KEY", "")
    if not key:
        raise RuntimeError("FCRA_DATA_KEY is not set; the employment service is closed until it is.")
    return Fernet(key.encode())


def configured() -> tuple[bool, list[str]]:
    """The service opens only when the encryption key and the CRA's phone number are set and FCRA_SERVICE_OPEN=1
    (turned on only after Quality and Risk passes the build; ops/FCRA-RUNBOOK.md)."""
    missing = [k for k in ("FCRA_DATA_KEY", "CRA_PHONE") if not os.environ.get(k)]
    if os.environ.get("FCRA_SERVICE_OPEN") != "1":
        missing.append("FCRA_SERVICE_OPEN=1")
    return (not missing, missing)


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.executescript(SCHEMA)
    return c


def _enc(obj) -> bytes:
    return _fernet().encrypt(json.dumps(obj, separators=(",", ":")).encode())


def _dec(blob) -> dict:
    return json.loads(_fernet().decrypt(blob).decode())


def _hmac(msg: str) -> str:
    import hashlib
    import hmac
    return hmac.new(os.environ.get("FCRA_DATA_KEY", "").encode(), msg.encode(), hashlib.sha256).hexdigest()


def lookup_key(last_name: str, dob: str) -> str:
    """A keyed hash of surname + DOB, so a consumer's reports can be found without decrypting all rows."""
    return _hmac(f"{(last_name or '').strip().upper()}|{(dob or '').strip()}")


def dob_key(dob: str) -> str:
    """A keyed hash of the DOB alone: finds every report on a DOB, then names are compared after decryption
    (a misspelled or changed surname must not hide a report from a file disclosure)."""
    return _hmac(f"DOB|{(dob or '').strip()}")


def record_hash(record_key: str) -> str:
    """Suppressions store only a keyed hash of the list record's key (the key itself contains a name and DOB)."""
    return _hmac(f"REC|{record_key}")


def _same_person_name(a: dict, first: str, last: str) -> bool:
    """Strict: both names equal, or the full names score >= 0.86. Used where a wrong match would put one person's
    information on another's report (suppressions, statements of dispute)."""
    from core.name_match import score
    f1, l1 = (a.get("first_name") or "").strip().upper(), (a.get("last_name") or "").strip().upper()
    f2, l2 = (first or "").strip().upper(), (last or "").strip().upper()
    return bool(f1 and l1 and f1 == f2 and l1 == l2) or score(f"{f1} {l1}", f"{f2} {l2}") >= 0.86


def _names_agree(a: dict, first: str, last: str) -> bool:
    from core.name_match import score
    want = f"{first or ''} {last or ''}".strip()
    have = f"{a.get('first_name') or ''} {a.get('last_name') or ''}".strip()
    return (not first and not last) or score(want, have) >= 0.8 or \
        (last and (a.get("last_name") or "").strip().upper() == last.strip().upper()) or \
        (first and (a.get("first_name") or "").strip().upper() == first.strip().upper())


# --- accounts ---

def get_account(key_hash: str) -> dict | None:
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM accounts WHERE key_hash = ?", (key_hash,)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def create_account(key_hash: str, fields: dict, status: str, verification: dict, certifications: dict) -> dict:
    c = _conn()
    try:
        aid = "acct_" + uuid.uuid4().hex[:12]
        c.execute("INSERT INTO accounts (id, key_hash, business_name, org_npi, address, city, state, zip, "
                  "contact_name, contact_email, phone, status, verification, certifications, created_at, "
                  "decided_at, decided_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (aid, key_hash, fields["business_name"], fields.get("org_npi"), fields.get("address"),
                   fields.get("city"), fields.get("state"), fields.get("zip"), fields.get("contact_name"),
                   fields.get("contact_email"), fields.get("phone"), status, json.dumps(verification),
                   json.dumps(certifications), _now(),
                   _now() if status != "pending" else None, "automatic" if status != "pending" else None))
        c.execute("UPDATE accounts SET certified_at = ? WHERE id = ?", (_now(), aid))
        c.commit()
    finally:
        c.close()
    return get_account(key_hash)


def list_accounts(status: str | None = None) -> list[dict]:
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        q = "SELECT * FROM accounts" + (" WHERE status = ?" if status else "") + " ORDER BY created_at"
        return [dict(r) for r in c.execute(q, (status,) if status else ())]
    finally:
        c.close()


def recertify(key_hash: str, certifications: dict) -> bool:
    c = _conn()
    try:
        cur = c.execute("UPDATE accounts SET certifications = ?, certified_at = ? WHERE key_hash = ?",
                        (json.dumps(certifications), _now(), key_hash))
        c.commit()
        return cur.rowcount == 1
    finally:
        c.close()


def set_account_status(account_id: str, status: str, by: str, notes: str = "") -> bool:
    c = _conn()
    try:
        cur = c.execute("UPDATE accounts SET status = ?, decided_at = ?, decided_by = ?, notes = ? WHERE id = ?",
                        (status, _now(), by, notes, account_id))
        c.commit()
        return cur.rowcount == 1
    finally:
        c.close()


# --- reports ---

def new_report_id() -> str:
    return "rpt_" + uuid.uuid4().hex[:12]


def log_reports(account_id: str, run_id: str, items: list[tuple[dict, dict]]) -> None:
    """Log every report of one order in a single transaction: all of them, or none (then no report is delivered)."""
    c = _conn()
    try:
        now = _now()
        c.execute("BEGIN")
        for consumer, report in items:
            c.execute("INSERT INTO reports (id, account_id, run_id, created_at, lookup, dob_lookup, consumer_enc, "
                      "report_enc, result) VALUES (?,?,?,?,?,?,?,?,?)",
                      (report["report_id"], account_id, run_id, now,
                       lookup_key(consumer.get("last_name", ""), consumer.get("dob", "")), dob_key(consumer.get("dob", "")),
                       _enc(consumer), _enc(report), report["result"]))
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def find_reports(last_name: str, dob: str, first_name: str = "") -> list[dict]:
    """Every report on a consumer, decrypted, newest first, with the employer that got it. Found by DOB, then
    kept if the first or last name agrees, so a misspelled or changed surname doesn't hide a report."""
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT r.*, a.business_name, a.address, a.city, a.state, a.zip, a.phone AS acct_phone "
                         "FROM reports r JOIN accounts a ON a.id = r.account_id WHERE r.dob_lookup = ? "
                         "ORDER BY r.created_at DESC", (dob_key(dob),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["consumer"] = _dec(d.pop("consumer_enc"))
            d["report"] = _dec(d.pop("report_enc"))
            if _names_agree(d["consumer"], first_name, last_name):
                out.append(d)
        return out
    finally:
        c.close()


def get_report(report_id: str) -> dict | None:
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["consumer"] = _dec(d.pop("consumer_enc"))
        d["report"] = _dec(d.pop("report_enc"))
        return d
    finally:
        c.close()


# --- disputes: suppressions (1681i(a)(5)) and statements of dispute (1681i(b)-(c)) ---

def add_suppression(first_name: str, last_name: str, dob: str, record_key: str, reason: str) -> str:
    """A record deleted after a dispute is never reported again for this person (DOB + both names + record)."""
    c = _conn()
    try:
        sid = "sup_" + uuid.uuid4().hex[:10]
        c.execute("INSERT INTO suppressions VALUES (?,?,?,?,?)",
                  (sid, dob_key(dob), record_hash(record_key), _now(),
                   _enc({"first_name": first_name, "last_name": last_name, "reason": reason, "record_key": record_key})))
        c.commit()
        return sid
    finally:
        c.close()


def suppressed_keys(first_name: str, last_name: str, dob: str) -> set[str]:
    """Record hashes suppressed for this person: same DOB and the same name (strict)."""
    c = _conn()
    try:
        out = set()
        for h, blob in c.execute("SELECT record_key, enc FROM suppressions WHERE dob_lookup = ?", (dob_key(dob),)):
            if _same_person_name(_dec(blob), first_name, last_name):
                out.add(h)
        return out
    finally:
        c.close()


def list_suppressions() -> list[dict]:
    c = _conn()
    try:
        return [dict(_dec(blob), id=i, created_at=t) for i, t, blob in
                c.execute("SELECT id, created_at, enc FROM suppressions ORDER BY created_at")]
    finally:
        c.close()


def add_statement(first_name: str, last_name: str, dob: str, text: str) -> str:
    c = _conn()
    try:
        sid = "stm_" + uuid.uuid4().hex[:10]
        c.execute("INSERT INTO statements VALUES (?,?,?,?)",
                  (sid, dob_key(dob), _now(), _enc({"first_name": first_name, "last_name": last_name, "text": text[:2000]})))
        c.commit()
        return sid
    finally:
        c.close()


def statements_for(first_name: str, last_name: str, dob: str) -> list[str]:
    c = _conn()
    try:
        out = []
        for (blob,) in c.execute("SELECT enc FROM statements WHERE dob_lookup = ? ORDER BY created_at", (dob_key(dob),)):
            d = _dec(blob)
            if _same_person_name(d, first_name, last_name):
                out.append(d["text"])
        return out
    finally:
        c.close()


def purge_old_reports() -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=365 * RETENTION_YEARS)).isoformat(timespec="seconds")
    c = _conn()
    try:
        cur = c.execute("DELETE FROM reports WHERE created_at < ?", (cutoff,))
        c.commit()
        return cur.rowcount
    finally:
        c.close()


# --- consumer requests (disclosure / dispute), logged by the admin script ---

def log_request(kind: str, details: dict, received_at: str | None = None) -> dict:
    received = received_at or _now()
    due = (datetime.fromisoformat(received) + timedelta(days=DISPUTE_DAYS)).isoformat(timespec="seconds")
    c = _conn()
    try:
        rid = "req_" + uuid.uuid4().hex[:10]
        c.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?)", (rid, kind, received, due, "open", _enc(details), None))
        c.commit()
        return {"id": rid, "kind": kind, "received_at": received, "due_at": due}
    finally:
        c.close()


def list_requests(open_only: bool = True) -> list[dict]:
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        q = "SELECT * FROM requests" + (" WHERE status = 'open'" if open_only else "") + " ORDER BY due_at"
        out = []
        for r in c.execute(q):
            d = dict(r)
            d["details"] = _dec(d.pop("enc"))
            out.append(d)
        return out
    finally:
        c.close()


def close_request(req_id: str, outcome: str) -> bool:
    c = _conn()
    try:
        row = c.execute("SELECT enc FROM requests WHERE id = ?", (req_id,)).fetchone()
        if not row:
            return False
        d = _dec(row[0])
        d["outcome"] = outcome
        c.execute("UPDATE requests SET status = 'closed', closed_at = ?, enc = ? WHERE id = ?", (_now(), _enc(d), req_id))
        c.commit()
        return True
    finally:
        c.close()
