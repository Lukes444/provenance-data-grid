"""Crawlable HTML endpoint reference at /endpoints.

Built from the app's own OpenAPI spec and the live price table
(core/x402_middleware._get_service_and_endpoint + config/services.yaml),
so it cannot drift from what the API serves and charges. /docs (Swagger)
is JavaScript-only and invisible to crawlers; this page is plain HTML.
"""

import html
import re

from core.config import get_pricing, credits_for_price
from core.free_tier import FREE_CALLS_PER_DAY

BASE = "https://pdg.neprovenance.com"

# Section order and headings. An operation goes in the first section whose
# tag it carries; operations tagged only billing/system are not listed.
SECTIONS = [
    ("screening", "List screening",
     "Screen up to 100 vendors, suppliers or other organizations (or people, for a permitted purpose) in one "
     "call against every list PDG holds, and get a dated screening record (JSON or PDF). Nothing you send is "
     "stored. Not for employment, credit, insurance, housing, licensing or other FCRA purposes; see /terms."),
    ("workflow", "Compliance workflows",
     "Multi-source checks in one call: vendor onboarding and provider verification."),
    ("intelligence", "Entity intelligence",
     "Cross-source entity reports with confidence scoring and Ed25519 attestation."),
    ("entity_verify", "Compliance and entity data",
     "OFAC sanctions, OIG LEIE exclusions, FINRA BrokerCheck, FDA recalls, "
     "CMS NPPES healthcare providers, SEC EDGAR and state business registries."),
    ("market_data", "Market data, weather and news", ""),
    ("web_extract", "Web extraction and search", ""),
    ("chain_reads", "Blockchain reads", "Base and Ethereum."),
    ("prediction_markets", "Prediction markets", "Polymarket and Kalshi."),
]


SPECIAL_PRICES = {"/screen/batch": "3 credits per person (API key)"}


def _slug(method: str, path: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (method + path).lower()).strip("-")


def _price(path: str) -> float | None:
    from core.x402_middleware import _get_service_and_endpoint, NO_CHARGE_PATHS
    if path in NO_CHARGE_PATHS:
        return 0.0
    se = _get_service_and_endpoint(re.sub(r"\{[^}]+\}", "x", path))
    return get_pricing(*se) if se else None


def _fmt_price(p: float | None) -> str:
    if p is None:
        return ""
    if p == 0:
        return "no charge"
    c = credits_for_price(p)
    return f"${p:g}/call or {c} credit{'s' if c > 1 else ''}"


def _example(method: str, path: str, params: list) -> str:
    url = BASE + re.sub(r"\{([^}]+)\}", r"<\1>", path)
    q = [f"{p['name']}=<{p['name']}>" for p in params
         if p.get("in") == "query" and p.get("required")]
    if q:
        url += "?" + "&".join(q)
    m = "" if method == "get" else f"-X {method.upper()} "
    return f'curl {m}"{url}" -H "X-API-Key: $PDG_KEY"'


def _paras(text: str) -> str:
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if lines and all(ln.startswith("- ") for ln in lines):
            out.append("<ul>" + "".join(f"<li>{html.escape(ln[2:])}</li>" for ln in lines) + "</ul>")
        elif lines:
            out.append("<p>" + html.escape(" ".join(lines)) + "</p>")
    return "".join(out)


def _group(spec: dict) -> dict[str, list]:
    grouped: dict[str, list] = {key: [] for key, _, _ in SECTIONS}
    for path, ops in spec.get("paths", {}).items():
        for method, op in ops.items():
            tags = op.get("tags") or []
            for key, _, _ in SECTIONS:
                if key in tags:
                    grouped[key].append((method, path, op))
                    break
    return grouped


def count_endpoints(spec: dict) -> int:
    """Public endpoint count, the same number /endpoints shows."""
    return sum(len(v) for v in _group(spec).values())


def build_endpoints_html(spec: dict) -> str:
    grouped = _group(spec)

    toc, body, count = [], [], 0
    for key, title, blurb in SECTIONS:
        items = grouped[key]
        if not items:
            continue
        toc.append(f'<li><a href="#{key}">{html.escape(title)}</a> ({len(items)})</li>')
        body.append(f'<section id="{key}"><h2>{html.escape(title)}</h2>')
        if blurb:
            body.append(f'<p class="lead">{html.escape(blurb)}</p>')
        for method, path, op in items:
            count += 1
            sid = _slug(method, path)
            params = op.get("parameters", [])
            price = SPECIAL_PRICES.get(path) or _fmt_price(_price(path))
            summary = op.get("summary") or path
            rows = "".join(
                "<tr><td><code>{n}</code>{r}</td><td>{w}</td><td>{d}</td></tr>".format(
                    n=html.escape(p["name"]),
                    r=' <span class="req">required</span>' if p.get("required") else "",
                    w=html.escape(p.get("in", "")),
                    d=html.escape(p.get("description") or p.get("schema", {}).get("description", "") or ""),
                ) for p in params)
            body.append(
                f'<article id="{sid}"><h3><span class="m">{method.upper()}</span> <code>{html.escape(path)}</code>'
                + (f' <span class="price">{price}</span>' if price else "")
                + f'</h3><p class="sum">{html.escape(summary)}</p>'
                + _paras(op.get("description") or "")
                + (f'<table><tr><th>Parameter</th><th>In</th><th>Description</th></tr>{rows}</table>' if rows else "")
                + f'<pre><code>{html.escape(_example(method, path, params))}</code></pre></article>'
            )
        body.append("</section>")

    desc = (f"Reference for all {count} Provenance Data Grid API endpoints: OFAC sanctions, OIG LEIE, "
            "FINRA BrokerCheck, FDA recalls, NPPES providers, SEC EDGAR, state registries, plus market, "
            "web and chain data. Prices per call.")
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>API Endpoints — Provenance Data Grid</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{BASE}/endpoints">
<link rel="icon" href="/static/favicon.ico">
<style>
:root{{--navy:#0b1344;--body:#374050;--muted:#6c718e;--terra:#9b3024;--border:#e8e8e4;--warm:#f5f5f0}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:Inter,system-ui,sans-serif;color:var(--body);font-size:15px;line-height:1.6}}
.w{{max-width:920px;margin:0 auto;padding:0 21px}}
header{{border-bottom:1px solid var(--border);padding:14px 0}}
header .w{{display:flex;gap:18px;flex-wrap:wrap;align-items:center}}
header a{{color:var(--navy);text-decoration:none;font-size:14px}}
header a.brand{{font-weight:700;margin-right:auto}}
h1,h2,h3{{color:var(--navy);line-height:1.2}}
h1{{font-size:2rem;margin:36px 0 8px}}
h2{{font-size:1.35rem;margin:44px 0 4px;padding-top:8px;border-top:1px solid var(--border)}}
h3{{font-size:1rem;margin:0 0 4px;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}}
.lead{{color:var(--muted);margin:0 0 16px}}
article{{padding:18px 0;border-bottom:1px solid var(--border)}}
.m{{font-size:11px;font-weight:700;color:var(--terra);letter-spacing:.05em}}
.price{{margin-left:auto;font-size:13px;color:var(--navy);font-weight:600}}
.sum{{margin:0 0 6px;font-weight:500}}
code{{font-family:'JetBrains Mono',ui-monospace,monospace;font-size:13px}}
pre{{background:var(--warm);padding:10px 12px;overflow-x:auto;border-radius:4px}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}}
th,td{{text-align:left;padding:5px 8px;border-bottom:1px solid var(--border);vertical-align:top}}
.req{{font-size:11px;color:var(--terra)}}
footer{{padding:30px 0;color:var(--muted);font-size:13px}}
footer a{{color:var(--muted)}}
</style></head><body>
<header><div class="w"><a class="brand" href="/">Provenance Data Grid</a>
<a href="/endpoints">Endpoints</a><a href="/methodology">Methodology</a><a href="/docs">Interactive docs</a><a href="/llms.txt">llms.txt</a>
<a href="/billing/plans">Pricing</a><a href="/support">Support</a></div></header>
<main class="w">
<h1>API endpoints</h1>
<p>{count} endpoints. The first {FREE_CALLS_PER_DAY} calls a day per IP, across all endpoints, are free, with no signup. After that, pay per call
with an API key (<a href="/billing/plans">credit packs</a>) or with USDC on Base via x402. Get a trial key with
<code>curl -X POST {BASE}/billing/trial/instant</code>. The same tools are available as an MCP server at
<code>{BASE}/mcp</code>. Data is screening-grade, not enterprise compliance-grade
(<a href="/terms">terms</a>).</p>
<ul>{''.join(toc)}</ul>
{''.join(body)}
</main>
<footer><div class="w">Provenance Data Grid is operated by <a href="https://neprovenance.com">New England Provenance LLC</a>.
Machine-readable: <a href="/openapi.json">OpenAPI</a> · <a href="/llms.txt">llms.txt</a> ·
<a href="/.well-known/mcp.json">MCP server card</a> · <a href="/sitemap.xml">sitemap</a></div></footer>
</body></html>"""


# Sections whose endpoints count as compliance screening for the
# "compliance from $X" line. Everything else is an "other endpoint".
COMPLIANCE_SECTIONS = ("screening", "workflow", "intelligence", "entity_verify")


def _usd(p: float) -> str:
    return f"${p:g}"


def price_floors(spec: dict) -> dict:
    """Starting prices quoted on the home page, llms.txt and discovery files.

    Computed from the same price table the API charges (no-charge endpoints
    excluded), so the "from" prices cannot drift from the real ones.
    """
    compliance, other = [], []
    for key, items in _group(spec).items():
        for _m, path, _op in items:
            p = _price(path)
            if p:
                (compliance if key in COMPLIANCE_SECTIONS else other).append(p)
    every = compliance + other
    return {
        "compliance_from": _usd(min(compliance)),
        "other_from": _usd(min(other)),
        "any_from": _usd(min(every)),
        "any_to": _usd(max(every)),
    }
