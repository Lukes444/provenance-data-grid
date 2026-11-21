"""Web extract + search service: URL-to-markdown, web search."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from core.config import get_cache_ttl, settings
from core.cache import cached_get, cached_set
from core.response import fleet_response
from services.web_extract.upstream import extract_url, search_brave

router = APIRouter(tags=["web_extract"])


@router.get("/web/extract", summary="Web extract — URL to clean LLM-ready markdown (Firefox Reader algorithm)")
async def web_extract(url: str = Query(..., description="URL to extract content from")):
    """Fetch a web page and extract its main content as clean LLM-ready markdown. Strips ads, navigation, scripts, and formatting noise. Same algorithm as Firefox Reader View."""
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    ttl = get_cache_ttl("web_extract", "extract")
    cache_key = url

    cached = cached_get("web_extract", "extract", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="direct-fetch", cached=True, endpoint="/web/extract")

    try:
        data = await extract_url(url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Fetch error: {e}")

    cached_set("web_extract", "extract", ttl, cache_key, data)
    return fleet_response(data, source="direct-fetch", endpoint="/web/extract")


class BatchRequest(BaseModel):
    urls: list[str]


@router.post("/web/extract-batch", summary="Batch web extract — up to 5 URLs to markdown in parallel")
async def web_extract_batch(req: BatchRequest):
    """Extract clean markdown from up to 5 URLs in parallel. Returns content for each URL with error handling per-URL."""
    if len(req.urls) > 5:
        raise HTTPException(status_code=400, detail="Maximum 5 URLs per batch request")
    if not req.urls:
        raise HTTPException(status_code=400, detail="At least one URL required")

    import asyncio
    results = []
    tasks = [extract_url(u) for u in req.urls]
    outcomes = await asyncio.gather(*tasks, return_exceptions=True)

    for url, outcome in zip(req.urls, outcomes):
        if isinstance(outcome, Exception):
            results.append({"url": url, "error": str(outcome)})
        else:
            results.append({"url": url, **outcome})

    return fleet_response(results, source="direct-fetch", endpoint="/web/extract-batch")


@router.get("/web/search", summary="Web search — structured results via Brave Search")
async def web_search(q: str = Query(..., description="Search query")):
    """Search the web and return structured results with titles, URLs, and descriptions. Powered by Brave Search."""
    if not settings.brave_search_api_key:
        raise HTTPException(status_code=503, detail="Search not configured (Brave API key missing)")

    ttl = get_cache_ttl("web_extract", "search")
    cache_key = q.lower().strip()

    cached = cached_get("web_extract", "search", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source="brave-search", cached=True, endpoint="/web/search")

    try:
        data = await search_brave(q)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Search error: {e}")

    cached_set("web_extract", "search", ttl, cache_key, data)
    return fleet_response(data, source="brave-search", endpoint="/web/search")
