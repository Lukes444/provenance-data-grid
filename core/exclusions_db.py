"""Exclusion lists beyond OIG LEIE (SAM.gov, state Medicaid, CMS), in SQLite.

The app's Postgres role cannot create tables, so these lists live in an
app-owned SQLite file, data/exclusions.db, written only by
scripts/refresh_exclusions.py and read by the API (read-only connections).

Each source is replaced atomically by replace_source(). Screening finds
candidates through a word index (exact word, or a word with the same first
three letters that core.name_match counts as the same word) and scores them
with core.name_match.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from core.name_match import POTENTIAL_MATCH, WEAK_MATCH, score, tokens, is_exact, _sim, looks_like_organization

DB_PATH = Path(os.environ.get("PDG_EXCLUSIONS_DB",
                              Path(__file__).resolve().parent.parent / "data" / "exclusions.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    source TEXT PRIMARY KEY, source_name TEXT, url TEXT, jurisdiction TEXT,
    list_as_of TEXT, loaded_at TEXT, entries INTEGER);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, ext_id TEXT, name TEXT NOT NULL,
    first TEXT, middle TEXT, last TEXT, business TEXT, npi TEXT, license TEXT,
    state TEXT, excl_type TEXT, excl_date TEXT, reinstated_date TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS words (word TEXT NOT NULL, entry_id INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_entries_source ON entries(source);
CREATE INDEX IF NOT EXISTS idx_entries_npi ON entries(npi);
CREATE INDEX IF NOT EXISTS idx_words_word ON words(word);
CREATE INDEX IF NOT EXISTS idx_words_entry ON words(entry_id);
"""

ROW_FIELDS = ("ext_id", "name", "first", "middle", "last", "business", "npi", "license",
              "state", "excl_type", "excl_date", "reinstated_date")


def _rw() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.executescript(SCHEMA)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _ro() -> sqlite3.Connection | None:
    if not DB_PATH.exists():
        return None
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=10)


def replace_source(source: str, source_name: str, url: str, jurisdiction: str,
                   list_as_of: str, rows: list[dict], min_ratio: float = 0.8) -> str:
    """Swap in a source's rows in one transaction.

    Each row needs `name` (the full display name); the other ROW_FIELDS are
    optional, and any extra keys go into `detail` as JSON. Refuses to load if
    the new count is below min_ratio of the current count.
    """
    rows = [r for r in rows if (r.get("name") or "").strip()]
    conn = _rw()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM entries WHERE source = ?", (source,))
        current = cur.fetchone()[0]
        if not rows or (current and len(rows) < min_ratio * current):
            raise SystemExit(f"{source}: refusing to load {len(rows)} rows (now {current})")
        cur.execute("BEGIN")
        cur.execute("DELETE FROM words WHERE entry_id IN (SELECT id FROM entries WHERE source = ?)", (source,))
        cur.execute("DELETE FROM entries WHERE source = ?", (source,))
        for r in rows:
            vals = [str(r.get(f) or "").strip() for f in ROW_FIELDS]
            detail = {k: v for k, v in r.items() if k not in ROW_FIELDS and v not in (None, "")}
            cur.execute(f"INSERT INTO entries (source, {', '.join(ROW_FIELDS)}, detail) VALUES "
                        f"(?, {', '.join('?' * len(ROW_FIELDS))}, ?)",
                        [source] + vals + [json.dumps(detail) if detail else None])
            eid = cur.lastrowid
            words = set(tokens(r["name"])) | set(tokens(r.get("business") or ""))
            cur.executemany("INSERT INTO words (word, entry_id) VALUES (?, ?)", [(w, eid) for w in words])
        cur.execute("INSERT OR REPLACE INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (source, source_name, url, jurisdiction, list_as_of,
                     datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows)))
        conn.commit()
    finally:
        conn.close()
    return f"{source}: loaded {len(rows)} (was {current}), list as of {list_as_of}"


def sources() -> list[dict]:
    conn = _ro()
    if conn is None:
        return []
    try:
        cur = conn.execute("SELECT source, source_name, url, jurisdiction, list_as_of, loaded_at, entries "
                           "FROM sources ORDER BY jurisdiction, source")
        keys = ("source", "source_name", "url", "jurisdiction", "list_as_of", "loaded_at", "entries")
        return [dict(zip(keys, r)) for r in cur.fetchall()]
    finally:
        conn.close()


def _candidate_ids(cur, q_words: list[str]) -> set[int]:
    ids: set[int] = set()
    for w in q_words:
        if len(w) < 3:
            cur.execute("SELECT entry_id FROM words WHERE word = ?", (w,))
            ids.update(r[0] for r in cur.fetchall())
            continue
        lo, hi = w[:3], w[:2] + chr(ord(w[2]) + 1)
        cur.execute("SELECT DISTINCT word FROM words WHERE word >= ? AND word < ?", (lo, hi))
        near = [x[0] for x in cur.fetchall() if _sim(w, x[0]) > 0]
        for x in near:
            cur.execute("SELECT entry_id FROM words WHERE word = ?", (x,))
            ids.update(r[0] for r in cur.fetchall())
    return ids


def screen(name: str, npi: str | None = None, limit: int = 10) -> dict:
    """Screen a name (and optional NPI) against every loaded exclusion source."""
    srcs = sources()
    out = {"query": name, "npi": npi, "sources": srcs, "match_threshold": POTENTIAL_MATCH,
           "match_count": 0, "matches": [], "weak_match_count": 0, "weak_matches": []}
    from core.screen_context import subject, ORG_NOTE, PERSON_NOTE
    subj = subject()
    if subj == "person":
        out.update(status="NOT_CHECKED", subject_filter=PERSON_NOTE)
        return out
    if subj == "organization":
        out["subject_filter"] = ORG_NOTE
    conn = _ro()
    if conn is None or not srcs:
        out["status"] = "UNAVAILABLE"
        return out
    try:
        cur = conn.cursor()
        q = (name or "").strip()
        q_words = tokens(q)
        ids = _candidate_ids(cur, q_words) if q_words else set()
        if len(ids) > 5000:  # a very common word alone; score only entries sharing 2+ words
            ids = set()
            for w in q_words:
                cur.execute("SELECT entry_id FROM words WHERE word = ?", (w,))
                ids.update(r[0] for r in cur.fetchall())
        if npi:
            cur.execute("SELECT id FROM entries WHERE npi = ?", (npi,))
            ids.update(r[0] for r in cur.fetchall())
        if not ids:
            out["status"] = "CLEAR"
            return out
        cols = ("id", "source", "ext_id", "name", "business", "npi", "license", "state",
                "excl_type", "excl_date", "reinstated_date", "detail", "first", "last")
        found = []
        id_list = list(ids)
        for i in range(0, len(id_list), 900):
            chunk = id_list[i:i + 900]
            cur.execute(f"SELECT {', '.join(cols)} FROM entries WHERE id IN ({','.join('?' * len(chunk))})", chunk)
            found.extend(dict(zip(cols, r)) for r in cur.fetchall())
    finally:
        conn.close()

    names = {s["source"]: s for s in srcs}
    strong, weak, info = [], [], []
    for e in found:
        if subj == "organization" and (e["first"] or e["last"] or not (e["business"] or looks_like_organization(e["name"]))):
            continue  # a record for an individual, or one that can't be told apart from one
        npi_hit = bool(npi) and e["npi"] == npi
        sc = max(score(q, e["name"]), score(q, e["business"] or "")) if q else 0.0
        if not npi_hit and sc < WEAK_MATCH:
            continue
        s = names.get(e["source"], {})
        m = {
            "list": s.get("source_name") or e["source"],
            "jurisdiction": s.get("jurisdiction"),
            "list_as_of": s.get("list_as_of"),
            "name": e["name"],
            "business": e["business"] or None,
            "npi": e["npi"] or None,
            "license": e["license"] or None,
            "state": e["state"] or None,
            "exclusion_type": e["excl_type"] or None,
            "exclusion_date": e["excl_date"] or None,
            "reinstated_date": e["reinstated_date"] or None,
            "match_type": "npi" if npi_hit else ("exact" if is_exact(q, e["name"]) else "fuzzy"),
            "similarity": 1.0 if npi_hit else sc,
        }
        if e["detail"]:
            m["detail"] = json.loads(e["detail"])
        if "not an exclusion" in (e["excl_type"] or "").lower():
            if npi_hit or sc >= POTENTIAL_MATCH:
                info.append(m)  # e.g. Medicare opt-out: reported, never flags
            continue
        (strong if npi_hit or sc >= POTENTIAL_MATCH else weak).append(m)
    def _dedupe(ms):
        seen, out_ = set(), []
        for m in ms:
            k = (m["list"], m["name"], m["npi"], m["exclusion_date"])
            if k not in seen:
                seen.add(k)
                out_.append(m)
        return out_
    strong, weak, info = _dedupe(strong), _dedupe(weak), _dedupe(info)
    strong.sort(key=lambda m: -m["similarity"])
    weak.sort(key=lambda m: -m["similarity"])
    out.update(match_count=len(strong), matches=strong[:limit],
               weak_match_count=len(weak), weak_matches=weak[:limit],
               informational_matches=info[:limit],
               status="FLAGGED" if strong else "CLEAR")
    return out
