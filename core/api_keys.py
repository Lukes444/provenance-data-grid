"""API key management with DB-backed storage."""

import hashlib
import logging
import secrets
import time
from threading import Lock

import psycopg2

from core.config import settings

logger = logging.getLogger("fleet.api_keys")


def _db_conn():
    kwargs = {
        "host": settings.fleet_db_host,
        "dbname": settings.fleet_db_name,
        "user": settings.fleet_db_user,
    }
    if settings.fleet_db_password:
        kwargs["password"] = settings.fleet_db_password
    return psycopg2.connect(**kwargs)


def _hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()


def init_api_keys_table():
    """Create the api_keys table if it doesn't exist."""
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fleet.api_keys (
                id serial PRIMARY KEY,
                key_hash text UNIQUE NOT NULL,
                key_prefix text NOT NULL,
                email text,
                credits_remaining integer DEFAULT 0,
                total_credits_purchased integer DEFAULT 0,
                stripe_customer_id text,
                stripe_session_id text,
                created_at timestamptz DEFAULT now(),
                last_used_at timestamptz
            )
        """)
        conn.commit()
        cur.close()
        conn.close()
        logger.info("api_keys table ready")
    except Exception as e:
        logger.error(f"Failed to init api_keys table: {e}")


def generate_api_key() -> str:
    return f"pdg_{secrets.token_urlsafe(32)}"


def provision_key(email: str, credits: int, stripe_customer_id: str = "", stripe_session_id: str = "") -> str:
    """Create a new API key and store it. Returns the plaintext key (only time it's visible)."""
    key = generate_api_key()
    key_hash = _hash_key(key)
    key_prefix = key[:12]

    conn = _db_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO fleet.api_keys
            (key_hash, key_prefix, email, credits_remaining, total_credits_purchased, stripe_customer_id, stripe_session_id, key_plaintext)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """, (key_hash, key_prefix, email, credits, credits, stripe_customer_id, stripe_session_id, key))
    conn.commit()
    cur.close()
    conn.close()
    return key


def add_credits(stripe_session_id: str, credits: int) -> bool:
    """Add credits to an existing key by Stripe session. Returns True if key found."""
    try:
        conn = _db_conn()
        cur = conn.cursor()
        # Find the most recent key for this customer's email via session
        cur.execute("""
            UPDATE fleet.api_keys
            SET credits_remaining = credits_remaining + %s,
                total_credits_purchased = total_credits_purchased + %s
            WHERE stripe_session_id = %s
            RETURNING id
        """, (credits, credits, stripe_session_id))
        row = cur.fetchone()
        conn.commit()
        cur.close()
        conn.close()
        return row is not None
    except Exception as e:
        logger.error(f"add_credits error: {e}")
        return False


def validate_and_debit(api_key: str, credits: int = 1) -> tuple[bool, str]:
    """Validate an API key and debit `credits` credits. Returns (valid, error_message)."""
    key_hash = _hash_key(api_key)

    try:
        conn = _db_conn()
        cur = conn.cursor()

        # Atomic debit
        cur.execute("""
            UPDATE fleet.api_keys
            SET credits_remaining = credits_remaining - %s, last_used_at = now()
            WHERE key_hash = %s AND credits_remaining >= %s
            RETURNING credits_remaining
        """, (credits, key_hash, credits))
        row = cur.fetchone()
        conn.commit()

        if row is not None:
            cur.close()
            conn.close()
            return True, ""

        # Distinguish invalid key vs. no credits
        cur.execute("SELECT credits_remaining FROM fleet.api_keys WHERE key_hash = %s", (key_hash,))
        check = cur.fetchone()
        cur.close()
        conn.close()

        if check is None:
            return False, "Invalid API key"
        return False, f"No credits remaining ({check[0]} left, this call needs {credits}). Purchase more at /billing/plans"

    except Exception as e:
        logger.error(f"API key validation error: {e}")
        return False, "Internal error validating API key"


TRIAL_CREDITS = 100
_TRIAL_RATE_LIMIT = 10  # max trial keys per minute globally
_trial_timestamps: list[float] = []
_trial_lock = Lock()


def _check_trial_rate_limit() -> bool:
    """Return True if under the global trial rate limit."""
    now = time.time()
    cutoff = now - 60
    with _trial_lock:
        _trial_timestamps[:] = [t for t in _trial_timestamps if t > cutoff]
        if len(_trial_timestamps) >= _TRIAL_RATE_LIMIT:
            return False
        _trial_timestamps.append(now)
        return True


def provision_trial_key(email: str) -> tuple[str | None, str]:
    """Provision a one-time trial key with 100 credits. Returns (key, error)."""
    if not email or "@" not in email:
        return None, "Valid email required"

    email = email.strip().lower()

    if not _check_trial_rate_limit():
        return None, "Too many trial keys requested. Please try again in a minute."

    try:
        conn = _db_conn()
        cur = conn.cursor()

        # One trial per email
        cur.execute(
            "SELECT 1 FROM fleet.api_keys WHERE email = %s AND stripe_session_id = 'trial' LIMIT 1",
            (email,),
        )
        if cur.fetchone():
            cur.close()
            conn.close()
            return None, "Trial key already issued for this email. Check your records or buy credits at /billing/plans"

        cur.close()
        conn.close()

        key = provision_key(
            email=email,
            credits=TRIAL_CREDITS,
            stripe_customer_id="",
            stripe_session_id="trial",
        )
        logger.info(f"Trial key provisioned for {email} ({TRIAL_CREDITS} credits)")
        return key, ""
    except Exception as e:
        logger.error(f"Trial key provisioning error: {e}")
        return None, "Internal error provisioning trial key"


_instant_trial_ips: dict[str, float] = {}  # ip -> timestamp
_instant_trial_lock = Lock()
INSTANT_TRIAL_COOLDOWN = 86400  # 1 per IP per 24 hours

_auto_provisioned_ips: set[str] = set()
_auto_provision_lock = Lock()
AUTO_PROVISION_THRESHOLD = 3  # auto-provision after this many free-tier calls


def provision_instant_trial(client_ip: str) -> tuple[str | None, str]:
    """Provision an instant trial key with no email required. IP-limited."""
    now = time.time()

    with _instant_trial_lock:
        last = _instant_trial_ips.get(client_ip, 0)
        if now - last < INSTANT_TRIAL_COOLDOWN:
            hours_left = int((INSTANT_TRIAL_COOLDOWN - (now - last)) / 3600) + 1
            return None, f"Instant trial already issued for this IP. Try again in ~{hours_left}h, or use POST /billing/trial with an email for another key."

    # Also check DB for existing instant trial from this IP
    ip_tag = f"instant:{client_ip}"
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT created_at FROM fleet.api_keys WHERE email = %s AND stripe_session_id = 'instant_trial' ORDER BY created_at DESC LIMIT 1",
            (ip_tag,),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()

        if row and row[0]:
            age = now - row[0].timestamp()
            if age < INSTANT_TRIAL_COOLDOWN:
                with _instant_trial_lock:
                    _instant_trial_ips[client_ip] = row[0].timestamp()
                hours_left = int((INSTANT_TRIAL_COOLDOWN - age) / 3600) + 1
                return None, f"Instant trial already issued for this IP. Try again in ~{hours_left}h, or use POST /billing/trial with an email for another key."
    except Exception as e:
        logger.error(f"Instant trial DB check error: {e}")

    if not _check_trial_rate_limit():
        return None, "Too many trial keys requested globally. Please try again in a minute."

    try:
        key = provision_key(
            email=ip_tag,
            credits=TRIAL_CREDITS,
            stripe_customer_id="",
            stripe_session_id="instant_trial",
        )
        with _instant_trial_lock:
            _instant_trial_ips[client_ip] = now
        logger.info(f"Instant trial provisioned for {client_ip} ({TRIAL_CREDITS} credits)")
        return key, ""
    except Exception as e:
        logger.error(f"Instant trial provisioning error: {e}")
        return None, "Internal error provisioning trial key"


_auto_key_cache: dict[str, str] = {}  # ip -> key (for reminders)


def get_auto_provisioned_key(client_ip: str) -> str | None:
    """Look up an already auto-provisioned key for this IP (from memory cache)."""
    return _auto_key_cache.get(client_ip)


def try_auto_provision(client_ip: str) -> str | None:
    """Auto-provision a trial key for an engaged free-tier user. Returns key or None."""
    with _auto_provision_lock:
        if client_ip in _auto_provisioned_ips:
            return None
        _auto_provisioned_ips.add(client_ip)

    # Check DB to avoid re-provisioning across restarts
    ip_tag = f"auto:{client_ip}"
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT key_plaintext FROM fleet.api_keys WHERE email = %s AND stripe_session_id = 'auto_trial' LIMIT 1",
            (ip_tag,),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row and row[0]:
            _auto_key_cache[client_ip] = row[0]
            return row[0]
        if row:
            return None
    except Exception as e:
        logger.error(f"Auto-provision DB check error: {e}")

    try:
        key = provision_key(
            email=ip_tag,
            credits=TRIAL_CREDITS,
            stripe_customer_id="",
            stripe_session_id="auto_trial",
        )
        _auto_key_cache[client_ip] = key
        logger.info(f"Auto-provisioned trial key for {client_ip} ({TRIAL_CREDITS} credits)")
        return key
    except Exception as e:
        logger.error(f"Auto-provision error: {e}")
        return None


def get_key_info(api_key: str) -> dict | None:
    """Get info about an API key."""
    key_hash = _hash_key(api_key)
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT key_prefix, email, credits_remaining, total_credits_purchased, created_at, last_used_at
            FROM fleet.api_keys WHERE key_hash = %s
        """, (key_hash,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row:
            return None
        return {
            "key_prefix": row[0],
            "email": row[1],
            "credits_remaining": row[2],
            "total_credits_purchased": row[3],
            "created_at": row[4].isoformat() if row[4] else None,
            "last_used_at": row[5].isoformat() if row[5] else None,
        }
    except Exception as e:
        logger.error(f"get_key_info error: {e}")
        return None


def is_paid_key(api_key: str) -> bool:
    """True for a key bought through Stripe checkout (session id cs_...), not a free trial key.

    Screening of individuals and the FCRA employment service need a key tied to a
    paying, identified customer (see /terms)."""
    if not api_key:
        return False
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute("SELECT stripe_session_id FROM fleet.api_keys WHERE key_hash = %s", (_hash_key(api_key),))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return bool(row and (row[0] or "").startswith("cs_"))
    except Exception as e:
        logger.error(f"is_paid_key error: {e}")
        return False


def key_hash(api_key: str) -> str:
    return _hash_key(api_key)


def refund_credits(api_key: str, credits: int) -> bool:
    """Give back credits for an order that failed after it was charged."""
    try:
        conn = _db_conn()
        cur = conn.cursor()
        cur.execute("UPDATE fleet.api_keys SET credits_remaining = credits_remaining + %s WHERE key_hash = %s",
                    (credits, _hash_key(api_key)))
        conn.commit()
        ok = cur.rowcount == 1
        cur.close()
        conn.close()
        return ok
    except Exception as e:
        logger.error(f"refund_credits error: {e}")
        return False
