"""Sanctions and export-control screening from local copies of the US government lists.

fleet.ofac_sdn holds the SDN list, the Consolidated (non-SDN) list and the
aliases of both (row ids are explained in scripts/refresh_lists.py). The
database proposes candidates; core.name_match scores them.
"""

import time

import psycopg2
from core.config import settings
from core import freshness
from core.name_match import POTENTIAL_MATCH, WEAK_MATCH, score, is_exact

_conn = None
_counts = {"at": 0.0, "data": None}


def _get_conn():
    global _conn
    if _conn is None or _conn.closed:
        kwargs = {"host": settings.fleet_db_host, "dbname": settings.fleet_db_name, "user": settings.fleet_db_user}
        if settings.fleet_db_password:
            kwargs["password"] = settings.fleet_db_password
        _conn = psycopg2.connect(**kwargs)
        _conn.autocommit = True
    return _conn


def _entry_counts(cur) -> dict:
    if _counts["data"] is None or time.time() - _counts["at"] > 600:
        cur.execute("""
            SELECT count(*) FILTER (WHERE ent_num NOT LIKE '%:%'),
                   count(*) FILTER (WHERE ent_num LIKE 'cons:%' AND ent_num NOT LIKE '%:aka:%'),
                   count(*) FILTER (WHERE ent_num LIKE 'csl:%' AND ent_num NOT LIKE '%:aka:%'),
                   count(*) FILTER (WHERE ent_num LIKE 'uk:%' AND ent_num NOT LIKE '%:aka:%'),
                   count(*) FILTER (WHERE ent_num LIKE '%:aka:%')
            FROM fleet.ofac_sdn""")
        sdn, cons, csl, uk, aka = cur.fetchone()
        _counts.update(at=time.time(), data={"sdn_entries": sdn, "non_sdn_entries": cons,
                                             "export_and_state_list_entries": csl, "uk_entries": uk,
                                             "aliases": aka})
    return _counts["data"]


def screen_name(name: str, limit: int = 10) -> dict:
    """Screen a name against the OFAC SDN and Consolidated lists, aliases included.

    Returns potential matches scored 0..1 (core.name_match). A potential match
    is not a confirmed hit; it means the name needs review.
    """
    global _conn
    q = (name or "").strip()
    for attempt in range(2):
        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT ent_num, sdn_name FROM fleet.ofac_sdn
                WHERE sdn_name %% %s OR %s <%% sdn_name
                ORDER BY GREATEST(similarity(sdn_name, %s), word_similarity(%s, sdn_name)) DESC
                LIMIT 80
            """, (q, q, q, q))
            cands = cur.fetchall()
            counts = _entry_counts(cur)
            best = {}
            for ent_num, cand_name in cands:
                key = ent_num.split(":aka:")[0]
                sc = score(q, cand_name)
                if sc >= WEAK_MATCH and sc > best.get(key, (0, ""))[0]:
                    best[key] = (sc, cand_name, ":aka:" in ent_num)
            rows = {}
            if best:
                cur.execute("SELECT ent_num, sdn_name, sdn_type, program, title, remarks FROM fleet.ofac_sdn "
                            "WHERE ent_num = ANY(%s)", (list(best),))
                rows = {r[0]: r for r in cur.fetchall()}
            cur.close()
            break
        except Exception:
            _conn = None
            if attempt == 1:
                raise

    matches = []
    for key, (sc, matched, via_alias) in sorted(best.items(), key=lambda x: -x[1][0]):
        r = rows.get(key)
        if not r:
            continue
        primary = r[1]
        exact = is_exact(q, matched)
        matches.append({
            "ent_num": key.replace("cons:", "").replace("csl:", "").replace("uk:", ""),
            "list": (r[4] if key.startswith(("csl:", "uk:")) else
                     "OFAC Consolidated (non-SDN)" if key.startswith("cons:") else "OFAC SDN"),
            "name": primary,
            "matched_name": matched,
            "match_type": ("exact" if exact else "fuzzy") + ("_alias" if via_alias else ""),
            "similarity": sc,
            "type": (r[2] or "entity").strip().lower() or "entity",
            "program": r[3] or None,
            "title": None if key.startswith(("csl:", "uk:")) else (r[4] or None),
            "remarks": r[5] or None,
        })
    from core.screen_context import subject, ORG_NOTE
    subject_note = None
    if subject() == "organization":
        matches = [m for m in matches if m["type"] != "individual"]
        subject_note = ORG_NOTE
    weak = [m for m in matches if m["similarity"] < POTENTIAL_MATCH]
    matches = [m for m in matches if m["similarity"] >= POTENTIAL_MATCH]
    total = len(matches)
    fresh = freshness.get("ofac")
    return {
        "query": name,
        "screened_against": ("OFAC SDN and Consolidated (non-SDN) lists; BIS Entity List, Denied Persons, "
                             "Unverified and Military End User lists; State ITAR debarred and nonproliferation "
                             "sanctions; UK Sanctions List; aliases included"),
        "total_sdn_entries": counts["sdn_entries"],
        "entries_screened": counts,
        "list_as_of": fresh.get("source_last_modified"),
        "export_lists_as_of": freshness.get("csl").get("source_last_updated"),
        "uk_list_as_of": freshness.get("uk").get("report_date"),
        "list_loaded_at": fresh.get("loaded_at"),
        "match_threshold": POTENTIAL_MATCH,
        "match_count": total,
        "matches": matches[:limit],
        "weak_match_count": len(weak),
        "weak_matches": weak[:limit],
        **({"subject_filter": subject_note} if subject_note else {}),
        "disclaimer": "A potential match is not a confirmed sanctions hit. Weak matches (a partial name, such as "
                      "one word of a longer listed name) are shown for context and do not flag. Review it against the full entry "
                      "(date of birth, nationality, address, IDs) and the official OFAC Sanctions List Search "
                      "before acting.",
    }
