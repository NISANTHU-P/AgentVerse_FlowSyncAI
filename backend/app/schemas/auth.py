"""
schemas/auth.py

Pydantic v2 schemas for authentication request/response contracts.

LoginRequest      — email + password credentials
TokenResponse     — access + refresh token pair returned on login/register
RefreshRequest    — refresh token submitted to obtain a new access token
TokenPayload      — decoded JWT claims (internal use only)
LogoutRequest     — refresh token to invalidate on logout
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field
from app.schemas.user import UserResponse


class LoginRequest(BaseModel):
    """Credentials submitted to the /auth/login endpoint."""
    email: EmailStr = Field(..., examples=["jane@example.com"])
    password: str = Field(..., min_length=1, examples=["Secure@123"])


class TokenResponse(BaseModel):
    """
    Token pair returned after successful login or registration.
    access_token  — short-lived JWT (default: 30 min)
    refresh_token — long-lived JWT (default: 7 days)
    """
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token TTL in seconds")


class AuthResponse(BaseModel):
    """
    Full authentication response: tokens + user profile.
    Returned on both /register and /login so the frontend
    can hydrate the user store in a single round-trip.
    """
    success: bool = True
    message: str
    data: TokenResponse
    user: UserResponse


class RefreshRequest(BaseModel):
    """Refresh token submitted to /auth/refresh."""
    refresh_token: str = Field(..., min_length=1)


class LogoutRequest(BaseModel):
    """
    Refresh token submitted to /auth/logout.
    The service invalidates this token so it cannot be reused.
    """
    refresh_token: str = Field(..., min_length=1)


class TokenPayload(BaseModel):
    """
    Decoded JWT claims — used internally by the security layer.
    Never serialized to an API response.

    sub   — user_id (subject)
    type  — "access" | "refresh"
    exp   — expiry timestamp (Unix epoch)
    iat   — issued-at timestamp (Unix epoch)
    jti   — JWT ID (unique per token, used for revocation)
    """
    sub: str
    type: str
    exp: datetime
    iat: datetime
    jti: str
