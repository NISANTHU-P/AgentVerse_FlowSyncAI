"""
core/security/jwt.py

JWT creation and validation for FlowSync AI.

Token architecture:
  access_token  — Short-lived (default 30 min). Sent in Authorization header.
  refresh_token — Long-lived (default 7 days). Used only at /auth/refresh.

Both tokens carry:
  sub  — user_id (UUID string)
  type — "access" | "refresh" (prevents refresh tokens being used as access)
  jti  — UUID per token (foundation for future revocation via Redis/DB)
  iat  — issued-at (UTC)
  exp  — expiry (UTC)

Security decisions:
  - HS256 algorithm — symmetric, fast, sufficient for single-service auth.
  - jwt_secret is separate from secret_key — rotating one does not affect the other.
  - Token type claim prevents token substitution attacks.
  - jti enables per-token revocation without invalidating all user sessions.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt

from app.config.settings import get_settings
from app.schemas.auth import TokenPayload
from app.core.exceptions import UnauthorizedException


_ALLOWED_ALGORITHMS = {"HS256", "HS384", "HS512"}


def _safe_algorithm(algorithm: str) -> str:
    """Guard: reject any algorithm not in the HMAC allowlist."""
    if algorithm not in _ALLOWED_ALGORITHMS:
        raise ValueError(f"Unsafe JWT algorithm rejected: {algorithm!r}")
    return algorithm


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def create_access_token(user_id: str) -> tuple[str, datetime]:
    """
    Create a signed access token for the given user_id.
    Returns (encoded_token, expiry_datetime).
    """
    settings = get_settings()
    now    = _utc_now()
    expiry = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub":  user_id,
        "type": "access",
        "jti":  str(uuid.uuid4()),
        "iat":  now,
        "exp":  expiry,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_safe_algorithm(settings.jwt_algorithm)), expiry


def create_refresh_token(user_id: str) -> tuple[str, datetime]:
    """
    Create a signed refresh token for the given user_id.
    Returns (encoded_token, expiry_datetime).
    """
    settings = get_settings()
    now    = _utc_now()
    expiry = now + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub":  user_id,
        "type": "refresh",
        "jti":  str(uuid.uuid4()),
        "iat":  now,
        "exp":  expiry,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_safe_algorithm(settings.jwt_algorithm)), expiry


def decode_token(token: str, expected_type: str) -> TokenPayload:
    """
    Decode and validate a JWT.

    Raises UnauthorizedException for:
      - Expired tokens
      - Invalid signatures
      - Wrong token type (e.g., refresh token used as access token)
      - Missing required claims
    """
    settings = get_settings()
    try:
        raw = jwt.decode(token, settings.jwt_secret, algorithms=[_safe_algorithm(settings.jwt_algorithm)])
    except JWTError:
        raise UnauthorizedException("Invalid or expired token.")

    token_type = raw.get("type")
    if token_type != expected_type:
        raise UnauthorizedException("Invalid or expired token.")

    try:
        return TokenPayload(
            sub=raw["sub"],
            type=raw["type"],
            exp=datetime.fromtimestamp(raw["exp"], tz=timezone.utc),
            iat=datetime.fromtimestamp(raw["iat"], tz=timezone.utc),
            jti=raw["jti"],
        )
    except (KeyError, TypeError):
        raise UnauthorizedException("Token is missing required claims.")
