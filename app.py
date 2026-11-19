"""Fleet — Agent Payment Infrastructure. Main FastAPI application."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse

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
    title="Fleet",
    description="Agent data services. Pay per call via x402.",
    version="0.1.0",
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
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


# --- Health and metrics ---

@app.get("/signing/public-key")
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


@app.get("/health")
async def health():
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


@app.get("/metrics")
async def get_metrics():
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
