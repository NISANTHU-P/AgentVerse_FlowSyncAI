"""
schemas/validators.py

Reusable field-level validators shared across all Pydantic schemas.
Centralizing validators here prevents duplication and ensures
consistent error messages across every schema that uses them.
"""

import re
import zoneinfo

_PASSWORD_RULES = [
    (r"[A-Z]", "at least one uppercase letter"),
    (r"[a-z]", "at least one lowercase letter"),
    (r"[0-9]", "at least one digit"),
    (r"[!@#$%^&*(),.?\":{}|<>_\-\+\=\[\]\\\/`~;']", "at least one special character"),
]


def validate_password_strength(password: str) -> str:
    """
    Enforce password complexity rules.
    Raises ValueError with a descriptive message on the first failed rule.
    """
    for pattern, requirement in _PASSWORD_RULES:
        if not re.search(pattern, password):
            raise ValueError(f"Password must contain {requirement}.")
    return password


def validate_timezone(tz: str) -> str:
    """
    Validate that the timezone string is a recognized IANA timezone.
    Uses Python's built-in zoneinfo — no external dependency required.
    """
    if tz == "UTC":
        return tz
    try:
        zoneinfo.ZoneInfo(tz)
    except (zoneinfo.ZoneInfoNotFoundError, KeyError):
        raise ValueError(
            f"'{tz}' is not a valid IANA timezone. "
            f"Examples: UTC, America/New_York, Europe/London, Asia/Kolkata."
        )
    return tz
