"""Builder code attribution for all supported platforms.

ERC-8021 suffix for Base transactions, builder code attachment for
Kalshi (DFlow), Polymarket (CLOB), and Hyperliquid orders.
"""

import struct
from core.config import settings

# ERC-8021 marker: 16 bytes of 0x8021 repeated
ERC8021_MARKER = bytes([0x80, 0x21]) * 8  # 16 bytes
ERC8021_SCHEMA_ID = 0x00  # schema version 0


def generate_erc8021_suffix(builder_code: str = "") -> bytes:
    """Generate the ERC-8021 attribution suffix for Base transactions.

    Format (read backwards from end of calldata):
      - 16 bytes: marker (0x802180218021...)
      - 1 byte: schema ID (0x00)
      - 1 byte: length of codes section
      - N bytes: builder codes as ASCII, comma-separated

    Returns empty bytes if no builder code configured.
    """
    code = builder_code or settings.base_builder_code
    if not code:
        return b""

    code_bytes = code.encode("ascii")
    length_byte = len(code_bytes).to_bytes(1, "big")
    schema_byte = ERC8021_SCHEMA_ID.to_bytes(1, "big")

    # Suffix: codes + length + schema + marker
    return code_bytes + length_byte + schema_byte + ERC8021_MARKER


def get_erc8021_hex_suffix() -> str:
    """Get the ERC-8021 suffix as a hex string (for appending to tx data)."""
    suffix = generate_erc8021_suffix()
    if not suffix:
        return ""
    return "0x" + suffix.hex()


def append_builder_code_to_tx(tx_data: bytes | str) -> bytes:
    """Append ERC-8021 builder code suffix to transaction calldata."""
    suffix = generate_erc8021_suffix()
    if not suffix:
        return tx_data if isinstance(tx_data, bytes) else bytes.fromhex(tx_data.replace("0x", ""))

    if isinstance(tx_data, str):
        tx_data = bytes.fromhex(tx_data.replace("0x", ""))

    return tx_data + suffix


# --- Kalshi / DFlow ---

def get_kalshi_builder_params() -> dict:
    """Get builder code and platform fee params for DFlow/Kalshi orders."""
    if not settings.kalshi_builder_code:
        return {}

    return {
        "builder_code": settings.kalshi_builder_code,
        # Platform fee in basis points (configurable, default 0 until confirmed)
        "platform_fee_bps": 0,
    }


# --- Polymarket ---

def get_polymarket_builder_code() -> str | None:
    """Get the Polymarket builder code (bytes32) for CLOB order attachment."""
    return settings.polymarket_builder_code or None


# --- Hyperliquid ---

def get_hyperliquid_builder_params() -> dict:
    """Get builder code params for Hyperliquid orders."""
    if not settings.hyperliquid_builder_code:
        return {}

    return {
        "builder": settings.hyperliquid_builder_code,
        # Max fee in basis points (Hyperliquid caps at 10 bps perps, 100 bps spot)
        "max_fee_rate": 10,  # 0.1% on perps
    }


# --- Summary ---

def get_all_builder_codes() -> dict:
    """Return status of all configured builder codes."""
    return {
        "base": {
            "configured": bool(settings.base_builder_code),
            "code": settings.base_builder_code[:8] + "..." if settings.base_builder_code else None,
            "suffix_hex": get_erc8021_hex_suffix()[:20] + "..." if get_erc8021_hex_suffix() else None,
        },
        "kalshi": {
            "configured": bool(settings.kalshi_builder_code),
        },
        "polymarket": {
            "configured": bool(settings.polymarket_builder_code),
        },
        "hyperliquid": {
            "configured": bool(settings.hyperliquid_builder_code),
        },
    }
