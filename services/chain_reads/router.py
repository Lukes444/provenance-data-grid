"""Chain reads service: EVM balance checks, gas, tx lookups, contract reads."""

from fastapi import APIRouter, HTTPException, Query

from core.config import get_cache_ttl, settings
from core.cache import cached_get, cached_set
from core.response import fleet_response

router = APIRouter(tags=["chain_reads"])

SUPPORTED_CHAINS = {
    "base": lambda: settings.base_rpc_url,
    "ethereum": lambda: settings.eth_rpc_url,
    "arbitrum": lambda: settings.arb_rpc_url,
}


def _get_rpc_url(chain: str) -> str:
    if chain not in SUPPORTED_CHAINS:
        raise HTTPException(
            status_code=400,
            detail=f"Chain '{chain}' not supported. Available: {', '.join(SUPPORTED_CHAINS)}",
        )
    url = SUPPORTED_CHAINS[chain]()
    if not url:
        raise HTTPException(status_code=503, detail=f"RPC not configured for chain '{chain}'")
    return url


@router.get("/chain/balance/{address}", summary="Wallet balance — native ETH + ERC-20 tokens on Base/Ethereum/Arbitrum")
async def chain_balance(
    address: str,
    chain: str = Query("base", description="Chain: base, ethereum, arbitrum"),
):
    """Get native + ERC-20 token balances for an address."""
    import re
    if not re.match(r'^0x[0-9a-fA-F]{40}$', address):
        raise HTTPException(status_code=400, detail=f"Invalid address format: must be 0x followed by 40 hex characters")

    rpc_url = _get_rpc_url(chain)
    ttl = get_cache_ttl("chain_reads", "balance")
    cache_key = f"{chain}:{address.lower()}"

    cached = cached_get("chain_reads", "balance", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source=f"rpc:{chain}", cached=True, endpoint="/chain/balance")

    try:
        from services.chain_reads.upstream import fetch_balance
        data = await fetch_balance(rpc_url, address, chain)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"RPC error: {e}")

    cached_set("chain_reads", "balance", ttl, cache_key, data)
    return fleet_response(data, source=f"rpc:{chain}", endpoint="/chain/balance")


@router.get("/chain/gas", summary="Gas price — current base fee and priority fee on Base/Ethereum/Arbitrum")
async def chain_gas(
    chain: str = Query("base", description="Chain: base, ethereum, arbitrum"),
):
    """Get current gas price and base fee."""
    rpc_url = _get_rpc_url(chain)
    ttl = get_cache_ttl("chain_reads", "gas")
    cache_key = chain

    cached = cached_get("chain_reads", "gas", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source=f"rpc:{chain}", cached=True, endpoint="/chain/gas")

    try:
        from services.chain_reads.upstream import fetch_gas
        data = await fetch_gas(rpc_url, chain)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"RPC error: {e}")

    cached_set("chain_reads", "gas", ttl, cache_key, data)
    return fleet_response(data, source=f"rpc:{chain}", endpoint="/chain/gas")


@router.get("/chain/tx/{tx_hash}", summary="Transaction lookup — details, receipt, and status by hash")
async def chain_tx(
    tx_hash: str,
    chain: str = Query("base", description="Chain: base, ethereum, arbitrum"),
):
    """Get transaction details and receipt."""
    import re
    if not re.match(r'^0x[0-9a-fA-F]{64}$', tx_hash):
        raise HTTPException(status_code=400, detail="Invalid transaction hash: must be 0x followed by 64 hex characters")

    rpc_url = _get_rpc_url(chain)
    ttl = get_cache_ttl("chain_reads", "tx")
    cache_key = f"{chain}:{tx_hash.lower()}"

    cached = cached_get("chain_reads", "tx", ttl, cache_key)
    if cached is not None:
        return fleet_response(cached, source=f"rpc:{chain}", cached=True, endpoint="/chain/tx")

    try:
        from services.chain_reads.upstream import fetch_tx
        data = await fetch_tx(rpc_url, tx_hash, chain)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"RPC error: {e}")

    if data is None:
        raise HTTPException(status_code=404, detail=f"Transaction not found: {tx_hash}")

    cached_set("chain_reads", "tx", ttl, cache_key, data)
    return fleet_response(data, source=f"rpc:{chain}", endpoint="/chain/tx")
