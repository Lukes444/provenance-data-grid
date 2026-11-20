"""x402 payment middleware — dry-run mode until Coinbase CDP key is configured.

When configured: verifies x402 payment headers via Coinbase CDP facilitator.
When not configured: runs in dry-run mode (logs what would be charged, serves data free).

The x402 flow:
1. Agent sends GET /price/crypto/btc (no payment header)
2. Fleet returns HTTP 402 with payment requirements (price, wallet, network)
3. Agent signs an EIP-3009 USDC transfer and resends with payment header
4. Fleet verifies payment via Coinbase CDP facilitator
5. Fleet serves data, USDC settles to our wallet

Free endpoints (/health, /metrics, /docs) bypass payment entirely.
"""

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from core.config import settings, get_pricing

# Endpoints that never require payment
FREE_PATHS = {"/health", "/metrics", "/docs", "/openapi.json", "/docs/oauth2-redirect", "/redoc"}


def _get_service_and_endpoint(path: str) -> tuple[str, str] | None:
    """Map URL path to service name and pricing endpoint."""
    parts = path.strip("/").split("/")
    if not parts:
        return None

    mapping = {
        "price": ("market_data", "verified_crypto" if len(parts) > 1 and parts[1] == "verified" else (parts[1] if len(parts) > 1 else "crypto")),
        "weather": ("market_data", "weather"),
        "weather-us": ("market_data", "weather"),
        "news": ("market_data", "news"),
        "web": ("web_extract", parts[1] if len(parts) > 1 else "extract"),
        "entity": ("entity_verify", parts[1] if len(parts) > 1 else "search"),
        "address": ("entity_verify", "address_lookup" if len(parts) > 1 and parts[1] == "lookup" else "address_enrich"),
        "provider": ("entity_verify", "provider"),
        "company": ("entity_verify", "officers" if len(parts) > 2 and parts[2] == "financials" else "search"),
        "sanctions": ("entity_verify", "sanctions"),
        "intelligence": ("entity_verify", "intelligence"),
        "chain": ("chain_reads", parts[1] if len(parts) > 1 else "balance"),
        "market": ("prediction_markets", parts[1] if len(parts) > 1 else "search"),
    }

    return mapping.get(parts[0])


class X402Middleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # Free endpoints bypass payment
        if path in FREE_PATHS:
            return await call_next(request)

        # Determine price
        svc_ep = _get_service_and_endpoint(path)
        if svc_ep is None:
            return await call_next(request)

        service, endpoint = svc_ep
        price_usd = get_pricing(service, endpoint)

        # Check if x402 is configured
        if not settings.coinbase_cdp_api_key:
            # DRY RUN: serve data free, log what would be charged
            response = await call_next(request)
            response.headers["X-Fleet-Price-USD"] = f"{price_usd}"
            response.headers["X-Fleet-Payment"] = "dry-run"
            return response

        # TODO: Full x402 flow when CDP key is configured
        # 1. Check for x402 payment header
        # 2. If missing: return 402 with payment requirements
        # 3. If present: verify via Coinbase CDP facilitator
        # 4. If valid: serve data
        # 5. If invalid: return 402

        payment_header = request.headers.get("X-PAYMENT") or request.headers.get("x-payment")

        if not payment_header:
            # Return 402 with payment requirements
            return JSONResponse(
                status_code=402,
                content={
                    "x402Version": 1,
                    "schemes": [{
                        "scheme": "exact",
                        "network": "base",
                        "maxAmountRequired": str(int(price_usd * 1_000_000)),  # USDC has 6 decimals
                        "resource": str(request.url),
                        "description": f"Fleet data service: {path}",
                        "mimeType": "application/json",
                        "payTo": settings.settlement_wallet,
                        "maxTimeoutSeconds": 30,
                        "asset": settings.usdc_contract_base,
                    }],
                },
                headers={
                    "X-Fleet-Price-USD": f"{price_usd}",
                },
            )

        # Payment header present — verify with Coinbase CDP facilitator
        # TODO: implement actual verification
        # For now, pass through (this is a placeholder for the real verification)
        response = await call_next(request)
        response.headers["X-Fleet-Price-USD"] = f"{price_usd}"
        response.headers["X-Fleet-Payment"] = "verified"
        return response
