"""Cryptographic response signing — Fleet's trust layer.

Every response from a data source we control (NPPES, OFAC, SEC, NE Provenance)
is signed with an Ed25519 key. Agents can verify the signature against our
published public key to confirm the data came from Fleet and wasn't tampered with.

For multi-source verified data (prices), the response includes each source's
value plus a consensus assessment, all signed as a bundle.

The keypair is generated once and stored in .fleet_signing_key (gitignored).
The public key is served at /signing/public-key for anyone to verify.

This is NOT "we trust CoinGecko" signing. This is:
- For owned data: "Fleet's database returned this record"
- For verified data: "Fleet queried 3 sources and they agreed within tolerance"
"""

import json
import hashlib
import time
from pathlib import Path

from nacl.signing import SigningKey, VerifyKey
from nacl.encoding import HexEncoder

FLEET_ROOT = Path(__file__).parent.parent
KEY_PATH = FLEET_ROOT / ".fleet_signing_key"
PUBKEY_PATH = FLEET_ROOT / ".fleet_signing_pubkey"


def _load_or_create_keypair() -> tuple[SigningKey, VerifyKey]:
    """Load existing keypair or generate a new one."""
    if KEY_PATH.exists():
        with open(KEY_PATH, "rb") as f:
            signing_key = SigningKey(f.read(), encoder=HexEncoder)
    else:
        signing_key = SigningKey.generate()
        with open(KEY_PATH, "wb") as f:
            f.write(signing_key.encode(encoder=HexEncoder))
        # Restrict permissions
        KEY_PATH.chmod(0o600)

    verify_key = signing_key.verify_key

    # Always write public key (safe to share)
    with open(PUBKEY_PATH, "wb") as f:
        f.write(verify_key.encode(encoder=HexEncoder))

    return signing_key, verify_key


_signing_key, _verify_key = _load_or_create_keypair()


def get_public_key_hex() -> str:
    """Return the public verification key as hex string."""
    return _verify_key.encode(encoder=HexEncoder).decode("ascii")


def sign_response(data: dict, attestation_type: str = "owned") -> dict:
    """Sign a response payload and return the signed envelope.

    attestation_type:
      - "owned": data from Fleet's own database (NPPES, OFAC, SEC local, NEP)
      - "verified": multi-source consensus (prices with agreement check)
      - "passthrough": unsigned, data from a single external source

    For "passthrough", no signature is added — honesty about what we can attest to.
    """
    if attestation_type == "passthrough":
        return data

    # Build the canonical payload to sign
    sign_payload = {
        "data": data.get("data"),
        "attestation": attestation_type,
        "timestamp": time.time(),
        "fleet_version": "0.1.0",
    }

    # Canonical JSON (sorted keys, no whitespace) for deterministic hashing
    canonical = json.dumps(sign_payload, sort_keys=True, separators=(",", ":"))
    payload_hash = hashlib.sha256(canonical.encode()).hexdigest()

    # Sign the hash
    signed = _signing_key.sign(payload_hash.encode(), encoder=HexEncoder)
    signature = signed.signature.decode("ascii")

    # Add attestation to response
    data["attestation"] = {
        "type": attestation_type,
        "payload_hash": payload_hash,
        "signature": signature,
        "public_key": get_public_key_hex(),
        "verify_url": "/signing/public-key",
        "algorithm": "Ed25519",
        "timestamp": sign_payload["timestamp"],
    }

    return data


def verify_signature(payload_hash: str, signature_hex: str) -> bool:
    """Verify a signature against our public key. For testing/validation."""
    try:
        _verify_key.verify(
            payload_hash.encode(),
            bytes.fromhex(signature_hex),
        )
        return True
    except Exception:
        return False


# --- Multi-source consensus ---

def assess_consensus(values: list[tuple[str, float]], tolerance_pct: float = 0.5) -> dict:
    """Check if multiple source values agree within tolerance.

    Args:
        values: list of (source_name, numeric_value) tuples
        tolerance_pct: max allowed deviation from median (default 0.5%)

    Returns dict with consensus assessment.
    """
    if not values:
        return {"consensus": False, "reason": "no_sources"}

    if len(values) == 1:
        return {
            "consensus": False,
            "reason": "single_source",
            "sources": [{"source": values[0][0], "value": values[0][1]}],
        }

    nums = [v[1] for v in values if v[1] is not None]
    if len(nums) < 2:
        return {"consensus": False, "reason": "insufficient_valid_sources"}

    median = sorted(nums)[len(nums) // 2]
    if median == 0:
        return {"consensus": False, "reason": "zero_median"}

    sources = []
    all_within_tolerance = True
    for source_name, value in values:
        if value is None:
            sources.append({"source": source_name, "value": None, "status": "unavailable"})
            continue

        deviation_pct = abs(value - median) / median * 100
        within = deviation_pct <= tolerance_pct
        if not within:
            all_within_tolerance = False

        sources.append({
            "source": source_name,
            "value": value,
            "deviation_pct": round(deviation_pct, 3),
            "within_tolerance": within,
        })

    return {
        "consensus": all_within_tolerance,
        "source_count": len(values),
        "valid_sources": len(nums),
        "median": median,
        "tolerance_pct": tolerance_pct,
        "sources": sources,
    }
