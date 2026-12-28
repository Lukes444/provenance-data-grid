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
  decided_at TEXT, decided_by TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY, account_id TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL,
  lookup TEXT NOT NULL, consumer_enc BLOB NOT NULL, report_enc BLOB NOT NULL, result TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS reports_lookup ON reports(lookup);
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
    """The service opens only when the encryption key and the CRA's phone number are set."""
    missing = [k for k in ("FCRA_DATA_KEY", "CRA_PHONE") if not os.environ.get(k)]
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


def lookup_key(last_name: str, dob: str) -> str:
    """A keyed hash of surname + DOB, so a consumer's reports can be found without decrypting all rows."""
    import hashlib
    import hmac
    secret = os.environ.get("FCRA_DATA_KEY", "").encode()
    msg = f"{(last_name or '').strip().upper()}|{(dob or '').strip()}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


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

def log_report(account_id: str, run_id: str, consumer: dict, report: dict, result: str) -> str:
    c = _conn()
    try:
        rid = "rpt_" + uuid.uuid4().hex[:12]
        c.execute("INSERT INTO reports VALUES (?,?,?,?,?,?,?,?)",
                  (rid, account_id, run_id, _now(), lookup_key(consumer.get("last_name", ""), consumer.get("dob", "")),
                   _enc(consumer), _enc(report), result))
        c.commit()
        return rid
    finally:
        c.close()


def find_reports(last_name: str, dob: str) -> list[dict]:
    """Every report on a consumer (by surname and DOB), decrypted, newest first, with the employer that got it."""
    c = _conn()
    try:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT r.*, a.business_name, a.address, a.city, a.state, a.zip, a.phone AS acct_phone "
                         "FROM reports r JOIN accounts a ON a.id = r.account_id WHERE r.lookup = ? "
                         "ORDER BY r.created_at DESC", (lookup_key(last_name, dob),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["consumer"] = _dec(d.pop("consumer_enc"))
            d["report"] = _dec(d.pop("report_enc"))
            out.append(d)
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
