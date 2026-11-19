"""Upstream RPC calls for chain reads. Uses web3.py."""

from web3 import Web3, AsyncWeb3, AsyncHTTPProvider
from web3.middleware import ExtraDataToPOAMiddleware


async def _get_w3(rpc_url: str) -> AsyncWeb3:
    w3 = AsyncWeb3(AsyncHTTPProvider(rpc_url))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    return w3


async def fetch_balance(rpc_url: str, address: str, chain: str) -> dict:
    w3 = await _get_w3(rpc_url)
    address = Web3.to_checksum_address(address)

    balance_wei = await w3.eth.get_balance(address)
    balance_eth = float(Web3.from_wei(balance_wei, "ether"))

    return {
        "address": address,
        "chain": chain,
        "native_balance": balance_eth,
        "native_symbol": "ETH",
        "native_balance_wei": str(balance_wei),
    }


async def fetch_gas(rpc_url: str, chain: str) -> dict:
    w3 = await _get_w3(rpc_url)

    gas_price = await w3.eth.gas_price
    block = await w3.eth.get_block("latest")
    base_fee = block.get("baseFeePerGas", 0)

    return {
        "chain": chain,
        "gas_price_gwei": float(Web3.from_wei(gas_price, "gwei")),
        "base_fee_gwei": float(Web3.from_wei(base_fee, "gwei")),
        "block_number": block["number"],
        "block_timestamp": block.get("timestamp"),
    }


async def fetch_tx(rpc_url: str, tx_hash: str, chain: str) -> dict | None:
    w3 = await _get_w3(rpc_url)

    try:
        tx = await w3.eth.get_transaction(tx_hash)
    except Exception:
        return None

    if tx is None:
        return None

    receipt = None
    try:
        receipt = await w3.eth.get_transaction_receipt(tx_hash)
    except Exception:
        pass

    result = {
        "hash": tx_hash,
        "chain": chain,
        "from": tx.get("from"),
        "to": tx.get("to"),
        "value_eth": float(Web3.from_wei(tx.get("value", 0), "ether")),
        "gas_price_gwei": float(Web3.from_wei(tx.get("gasPrice", 0), "gwei")),
        "nonce": tx.get("nonce"),
        "block_number": tx.get("blockNumber"),
        "input_data_length": len(tx.get("input", b"")),
    }

    if receipt:
        result["status"] = "success" if receipt.get("status") == 1 else "reverted"
        result["gas_used"] = receipt.get("gasUsed")
        result["effective_gas_price_gwei"] = float(
            Web3.from_wei(receipt.get("effectiveGasPrice", 0), "gwei")
        )

    return result
