"""Input sanitization and security checks.

Prevents SQL injection, XSS, and other injection attacks on query parameters.
All user input from query params should pass through sanitize() before
being used in database queries or reflected in responses.
"""

import re

# Max lengths for user inputs
MAX_NAME_LENGTH = 200
MAX_ADDRESS_LENGTH = 200
MAX_URL_LENGTH = 2000
MAX_QUERY_LENGTH = 500

# Characters that should never appear in entity names or addresses
DANGEROUS_CHARS = re.compile(r"[;'\"\\\x00-\x1f]")

# SQL injection patterns
SQL_PATTERNS = re.compile(
    r"(--|/\*|\*/|xp_|exec\s|execute\s|select\s.*from|insert\s.*into|"
    r"update\s.*set|delete\s.*from|drop\s|alter\s|union\s.*select|"
    r"or\s+1\s*=\s*1|and\s+1\s*=\s*1)",
    re.IGNORECASE,
)


def sanitize_name(name: str, max_length: int = MAX_NAME_LENGTH) -> str:
    """Sanitize a business/person name query parameter."""
    if not name:
        return ""
    name = name.strip()[:max_length]
    name = DANGEROUS_CHARS.sub("", name)
    return name


def sanitize_address(address: str) -> str:
    """Sanitize an address query parameter."""
    if not address:
        return ""
    address = address.strip()[:MAX_ADDRESS_LENGTH]
    address = DANGEROUS_CHARS.sub("", address)
    return address


def sanitize_state(state: str) -> str:
    """Sanitize and validate a US state code."""
    if not state:
        return ""
    state = state.strip().upper()[:2]
    if not re.match(r"^[A-Z]{2}$", state):
        return ""
    return state


def sanitize_url(url: str) -> str:
    """Sanitize a URL parameter."""
    if not url:
        return ""
    url = url.strip()[:MAX_URL_LENGTH]
    # Must start with http(s)
    if not url.startswith(("http://", "https://")):
        return ""
    return url


def sanitize_query(query: str) -> str:
    """Sanitize a free-text search query."""
    if not query:
        return ""
    query = query.strip()[:MAX_QUERY_LENGTH]
    # Remove dangerous characters but allow more flexibility than name/address
    query = re.sub(r"[\x00-\x1f]", "", query)
    return query


def looks_like_injection(value: str) -> bool:
    """Check if a value looks like a SQL injection attempt."""
    return bool(SQL_PATTERNS.search(value))
