"""Upstream fetchers for web extraction. Extract uses local libs, search uses Brave API."""

import hashlib
from io import BytesIO

from lxml.html import document_fromstring, tostring as html_tostring
from readability import Document as ReadabilityDocument
from markdownify import markdownify

from core.http_client import get_client
from core.config import settings

MAX_CONTENT_BYTES = 500_000  # 500KB


async def extract_url(url: str) -> dict:
    client = await get_client()

    resp = await client.get(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; FleetBot/1.0; +https://fleet.neprovenance.com)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    resp.raise_for_status()

    content_type = resp.headers.get("content-type", "")

    # Only process HTML
    if "html" not in content_type and "xml" not in content_type:
        return {
            "url": url,
            "title": None,
            "content": resp.text[:MAX_CONTENT_BYTES],
            "content_type": content_type,
            "length": len(resp.text),
            "format": "raw",
        }

    html = resp.text[:MAX_CONTENT_BYTES * 2]  # readability needs some headroom

    # Extract main content using readability (same algo as Firefox Reader View)
    try:
        doc = ReadabilityDocument(html)
        title = doc.short_title()
        summary_html = doc.summary()

        # Convert to clean markdown
        markdown = markdownify(
            summary_html,
            heading_style="ATX",
            strip=["img", "script", "style", "iframe"],
        ).strip()
    except Exception:
        # Readability/markdownify can fail on malformed HTML — return raw text
        title = None
        markdown = resp.text[:MAX_CONTENT_BYTES]

    # Truncate if still too long
    if len(markdown) > MAX_CONTENT_BYTES:
        markdown = markdown[:MAX_CONTENT_BYTES] + "\n\n[content truncated]"

    return {
        "url": url,
        "title": title,
        "content": markdown,
        "content_type": "text/markdown",
        "length": len(markdown),
        "format": "markdown",
    }


async def search_brave(query: str, count: int = 5) -> dict:
    if not settings.brave_search_api_key:
        raise RuntimeError("Brave Search API key not configured")

    client = await get_client()

    resp = await client.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={
            "q": query,
            "count": count,
            "text_decorations": "false",
            "safesearch": "moderate",
        },
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": settings.brave_search_api_key,
        },
    )
    resp.raise_for_status()
    data = resp.json()

    results = []
    for item in data.get("web", {}).get("results", [])[:count]:
        results.append({
            "title": item.get("title"),
            "url": item.get("url"),
            "description": item.get("description"),
            "age": item.get("age"),
        })

    return {
        "query": query,
        "result_count": len(results),
        "results": results,
    }
