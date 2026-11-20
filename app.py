"""Fleet — Agent Payment Infrastructure. Main FastAPI application."""

import time
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.config import settings, is_service_enabled
from core.metrics import metrics
from core.cache import cache_stats
from core.http_client import close_client
from core.x402_middleware import X402Middleware
from core.rate_limit import check_rate_limit, get_rate_limit_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print(f"Fleet starting on {settings.host}:{settings.port}")
    yield
    # Shutdown
    await close_client()
    print("Fleet shut down")


app = FastAPI(
    title="Fleet Data Services",
    description=(
        "Verified data for AI agents. 28 endpoints across entity intelligence, "
        "sanctions screening, healthcare providers, SEC filings, crypto prices, "
        "weather, and news. Multi-source verification with Ed25519 attestation. "
        "Pay per call via x402 (USDC on Base). US-based infrastructure."
    ),
    version="0.1.0",
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    docs_url="/docs",
    openapi_tags=[
        {"name": "intelligence", "description": "Cross-source entity intelligence with confidence scoring and signing. Premium tier."},
        {"name": "entity_verify", "description": "Business entity search, SEC filings, healthcare providers, sanctions screening."},
        {"name": "market_data", "description": "Crypto prices (single and multi-source verified), stocks, weather, news."},
        {"name": "chain_reads", "description": "Blockchain RPC: balances, gas prices, transaction details."},
        {"name": "prediction_markets", "description": "Prediction market search and quotes (Polymarket, Kalshi)."},
        {"name": "web_extract", "description": "Web page extraction to markdown and web search."},
        {"name": "system", "description": "Health, metrics, signing public key."},
    ],
)

# x402 payment middleware (dry-run until CDP key is configured)
app.add_middleware(X402Middleware)


# --- Mount service routers ---

if is_service_enabled("market_data"):
    from services.market_data.router import router as market_data_router
    app.include_router(market_data_router)

if is_service_enabled("web_extract"):
    from services.web_extract.router import router as web_extract_router
    app.include_router(web_extract_router)

if is_service_enabled("chain_reads"):
    from services.chain_reads.router import router as chain_reads_router
    app.include_router(chain_reads_router)

if is_service_enabled("entity_verify"):
    from services.entity_verify.router import router as entity_verify_router
    app.include_router(entity_verify_router)

if is_service_enabled("prediction_markets"):
    from services.prediction_markets.router import router as prediction_markets_router
    app.include_router(prediction_markets_router)


# --- Trust page + static assets ---

STATIC_DIR = Path(__file__).parent / "static"

# Serve static assets (favicon, og-image, apple-touch-icon)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    from fastapi.responses import FileResponse
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def trust_page():
    index = STATIC_DIR / "index.html"
    if index.exists():
        return HTMLResponse(content=index.read_text())
    return HTMLResponse(content="<h1>Fleet Data Services</h1><p><a href='/docs'>API Docs</a></p>")


# --- Health and metrics ---

@app.get("/signing/public-key", tags=["system"])
async def signing_public_key():
    """Public key for verifying Fleet response signatures.

    Use this to verify any response with an 'attestation' field.
    Algorithm: Ed25519. Signature covers SHA-256 of canonical JSON payload.
    """
    from core.signing import get_public_key_hex
    return {
        "public_key": get_public_key_hex(),
        "algorithm": "Ed25519",
        "usage": "Verify the 'attestation.signature' field in signed responses. "
                 "The signature covers SHA-256(canonical_json(data + attestation_type + timestamp)).",
    }


@app.get("/health", tags=["system"])
async def health():
    """Service health with upstream source status. Returns 'ok' or 'degraded' with details on which sources are down."""
    from core.fallback import get_upstream_health

    services = {}
    for svc in ["chain_reads", "web_extract", "entity_verify", "market_data", "prediction_markets"]:
        services[svc] = "enabled" if is_service_enabled(svc) else "disabled"

    upstream = get_upstream_health()
    degraded = [k for k, v in upstream.items() if v.get("status") == "degraded"]

    return {
        "status": "degraded" if degraded else "ok",
        "services": services,
        "upstream": upstream,
        "degraded_sources": degraded,
    }


@app.get("/metrics", tags=["system"])
async def get_metrics():
    """Call counts, response times, revenue, cache stats, and unique payers per endpoint."""
    return {
        **metrics.get_metrics(),
        "cache": cache_stats(),
    }


@app.middleware("http")
async def track_and_limit(request: Request, call_next):
    path = request.url.path

    # Rate limit (skip free paths)
    if path not in ("/health", "/metrics", "/docs", "/openapi.json", "/docs/oauth2-redirect", "/redoc"):
        client_ip = request.client.host if request.client else "unknown"
        key = get_rate_limit_key(client_ip, path.split("/")[1] if "/" in path else path)
        allowed, remaining = check_rate_limit(key, per_minute=60)
        if not allowed:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded. Max 60 requests per minute per endpoint."},
                headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )

    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    # Don't track health/metrics endpoints
    if path not in ("/health", "/metrics", "/docs", "/openapi.json"):
        metrics.record_call(
            endpoint=path,
            response_ms=elapsed_ms,
            price_usd=0,  # Will be set by x402 middleware when added
            cached=response.headers.get("X-Fleet-Cached") == "true",
            error=response.status_code >= 400,
        )

    response.headers["X-Fleet-Response-Ms"] = f"{elapsed_ms:.1f}"
    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )
