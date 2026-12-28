"""/methodology: what PDG screens against, each list's date, and how matching works.

Built on each request from the live freshness data, so it never goes stale.
"""

import html

from core import freshness


def _row(name: str, juris: str, as_of: str, entries, url: str = "") -> str:
    n = html.escape(name)
    if url:
        n = f'<a href="{html.escape(url)}" rel="nofollow">{n}</a>'
    e = f"{entries:,}" if isinstance(entries, int) else html.escape(str(entries or ""))
    return f"<tr><td>{n}</td><td>{html.escape(juris)}</td><td>{html.escape(as_of or 'not published')}</td><td>{e}</td></tr>"


def build_methodology_html() -> str:
    from core.exclusions_db import sources
    from services.screening.router import METHOD, NOT_A_CERTIFICATION
    rows = []
    o, c, u, l = (freshness.get(k) for k in ("ofac", "csl", "uk", "leie"))
    if o:
        rows.append(_row("OFAC Specially Designated Nationals (SDN) list", "US Treasury", o.get("source_last_modified"),
                         o.get("sdn_entries"), "https://ofac.treasury.gov/sanctions-list-service"))
        rows.append(_row("OFAC Consolidated (non-SDN) lists", "US Treasury", o.get("cons_last_modified"),
                         o.get("non_sdn_entries"), "https://ofac.treasury.gov/sanctions-list-service"))
    for name, as_of in sorted((c.get("source_last_updated") or {}).items()):
        rows.append(_row(name, "US Commerce / State", as_of, (c.get("entries") or {}).get(name),
                         "https://www.trade.gov/consolidated-screening-list"))
    if u:
        rows.append(_row("UK Sanctions List", "UK FCDO", u.get("report_date"), u.get("entries"),
                         "https://www.gov.uk/government/publications/the-uk-sanctions-list"))
    if l:
        rows.append(_row("List of Excluded Individuals/Entities (LEIE)", "HHS OIG", l.get("source_last_modified"),
                         l.get("entries"), "https://oig.hhs.gov/exclusions/"))
    for s in sources():
        rows.append(_row(s["source_name"], s["jurisdiction"] or "", s["list_as_of"] or s["loaded_at"], s["entries"], s["url"]))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Screening methodology and sources — Provenance Data Grid</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Which sanctions, export-control and exclusion lists Provenance Data Grid screens against, the date of each list, and how name matching works.">
<link rel="canonical" href="https://pdg.neprovenance.com/methodology">
<style>body{{font-family:system-ui;max-width:900px;margin:40px auto;padding:0 20px;color:#222;line-height:1.6}}
h1{{font-size:26px}}h2{{font-size:19px;margin-top:32px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}}th{{background:#f4f4f6}}
.note{{background:#f7f7f2;border-left:3px solid #b8860b;padding:10px 14px}}</style></head><body>
<p><a href="/">Provenance Data Grid</a> &rsaquo; Methodology</p>
<h1>Screening methodology and sources</h1>
<p>Provenance Data Grid screens names against public government lists. This page is generated from the
live data, so the dates below are the dates of the lists our screening uses right now.</p>

<h2>Lists screened</h2>
<table><tr><th>List</th><th>Publisher</th><th>List date</th><th>Entries</th></tr>
{''.join(rows)}
</table>
<p>Every source is checked for a new version every 6 hours (state lists and SAM.gov daily), and a new
version replaces the old one in a single step, only after checks that it is complete. Aliases and name
variations published with each list are screened too. Every screening result carries the date of each list.</p>

<h2>How matching works</h2>
<p>{html.escape(METHOD)}</p>
<p>Shown for information only, never as a match: Medicare opt-outs (opting out of Medicare is not an exclusion) and Indiana's for-cause termination list (Indiana says it is historical and not an exclusion list).</p>

<h2>What a result means</h2>
<p class="note">{html.escape(NOT_A_CERTIFICATION)} Provenance Data Grid is screening-grade: suitable for a first
pass and for documenting that a check was run. It is not an enterprise compliance system and does not satisfy
bank BSA/AML requirements on its own.</p>

<h2>Not yet covered</h2>
<p>State Medicaid lists not shown in the table above are not checked. Among them: New Hampshire (its site blocks automated
download) and Michigan. Rhode Island publishes no state list and refers providers to the federal LEIE and SAM.gov lists,
which are checked. Politically exposed persons (PEP) and adverse media are not covered.</p>

<p><a href="/endpoints">All endpoints</a> · <a href="/terms">Terms</a> · <a href="/privacy">Privacy</a> ·
<a href="/support">Support</a></p>
</body></html>"""
