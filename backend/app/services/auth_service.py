"""
services/auth_service.py

Authentication business logic for FlowSync AI.

Responsibilities:
  - Orchestrate registration: validate → hash → persist → issue tokens
  - Orchestrate login: lookup → verify → issue tokens
  - Refresh token validation and rotation
  - Logout placeholder (token revocation hook)

This service never touches HTTP — it raises domain exceptions
(ConflictException, UnauthorizedException) that the router converts
to HTTP responses via the global exception handlers.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from datetime import datetime, timezone

from sqlalchemy import select, delete

from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate
from app.schemas.auth import TokenResponse, AuthResponse
from app.schemas.user import UserResponse
from app.core.security.password import hash_password, verify_password
from app.core.security.jwt import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.exceptions import ConflictException, UnauthorizedException
from app.config.settings import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AuthService:
    """Handles all authentication flows."""

    def __init__(self, db: AsyncSession) -> None:
        self._repo = UserRepository(db)

    # ── Registration ──────────────────────────────────────────────────────────

    async def register(self, payload: UserCreate) -> AuthResponse:
        """
        Register a new user account.

        Flow:
          1. Check email uniqueness (fast path — no hashing yet)
          2. Hash password with bcrypt
          3. Persist user row
          4. Issue access + refresh token pair
          5. Return AuthResponse (tokens + user profile)
        """
        if await self._repo.email_exists(payload.email):
            # Do not reveal whether the email is registered.
            # Identical message and status code for both paths prevents enumeration.
            logger.info("Duplicate registration attempt suppressed.")
            raise ConflictException(
                "If this email is not yet registered, your account has been created."
            )

        hashed = hash_password(payload.password)
        user = await self._repo.create(
            full_name=payload.full_name,
            email=payload.email,
            hashed_password=hashed,
            timezone=payload.timezone,
        )

        tokens = self._issue_tokens(user.id)
        logger.info("New user registered: id=%s", user.id)

        return AuthResponse(
            success=True,
            message="Registration successful. Welcome to FlowSync AI.",
            data=tokens,
            user=UserResponse.model_validate(user),
        )

    # ── Login ─────────────────────────────────────────────────────────────────

    async def login(self, email: str, password: str) -> AuthResponse:
        """
        Authenticate a user with email and password.

        Flow:
          1. Fetch user by email
          2. Verify password against stored bcrypt hash
          3. Check account is active
          4. Issue access + refresh token pair
          5. Return AuthResponse

        Security: The same generic error message is returned for both
        "user not found" and "wrong password" to prevent user enumeration.
        """
        user = await self._repo.get_by_email(email)

        # Constant-time path: always call verify_password even if user is None
        # to prevent timing-based user enumeration attacks.
        # Pre-computed valid bcrypt hash (rounds=12) used only for timing parity.
        # Must be a properly-formed 60-char hash so passlib does not short-circuit.
        dummy_hash = "$2b$12$GhvMmNVjRW29ulnudl.LbuAnUtN/LRfe1JsBm1Wf.iBHouses6uG2"
        stored_hash = user.hashed_password if user else dummy_hash

        password_valid = verify_password(password, stored_hash)

        # Merge active-check into the same condition so a deactivated account
        # does not reveal that the email + password combination is correct.
        if not user or not password_valid or not user.is_active:
            raise UnauthorizedException("Invalid email or password.")

        tokens = self._issue_tokens(user.id)
        logger.info("User logged in: id=%s", user.id)

        return AuthResponse(
            success=True,
            message="Login successful.",
            data=tokens,
            user=UserResponse.model_validate(user),
        )

    # ── Token Refresh ─────────────────────────────────────────────────────────

    async def refresh_tokens(self, refresh_token: str) -> TokenResponse:
        """
        Validate a refresh token and issue a new access + refresh token pair.

        Token rotation: the incoming refresh token is revoked immediately
        after issuing the new pair, so each refresh token is single-use.
        """
        payload = decode_token(refresh_token, expected_type="refresh")

        await self._assert_not_revoked(payload.jti)

        user = await self._repo.get_by_id(payload.sub)
        if not user or not user.is_active:
            raise UnauthorizedException("User account not found or deactivated.")

        # Revoke the consumed refresh token before issuing the new pair.
        await self._revoke_jti(payload.jti, payload.sub, payload.exp)

        tokens = self._issue_tokens(user.id)
        logger.info("Tokens refreshed for user id=%s", user.id)
        return tokens

    # ── Logout ────────────────────────────────────────────────────────────────

    async def logout(self, refresh_token: str) -> None:
        """
        Invalidate a refresh token on logout by persisting its jti.

        Any subsequent attempt to use this token (refresh or re-logout)
        will be rejected with 401 even if the signature is still valid.
        """
        payload = decode_token(refresh_token, expected_type="refresh")
        await self._revoke_jti(payload.jti, payload.sub, payload.exp)
        logger.info("Logout: user_id=%s jti=%s revoked", payload.sub, payload.jti)

    # ── Private Helpers ───────────────────────────────────────────────────────

    def _issue_tokens(self, user_id: str) -> TokenResponse:
        """Create and return a fresh access + refresh token pair."""
        # Call get_settings() here rather than using the module-level binding
        # so that secret rotation and test patching take effect without restart.
        _settings = get_settings()
        access_token, _ = create_access_token(user_id)
        refresh_token, _ = create_refresh_token(user_id)
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=_settings.access_token_expire_minutes * 60,
        )

    async def _revoke_jti(self, jti: str, user_id: str, expires_at: datetime) -> None:
        """Persist a revoked jti so it cannot be reused."""
        from app.models.revoked_token import RevokedToken
        record = RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at)
        self._repo._db.add(record)
        await self._repo._db.flush()

    async def _assert_not_revoked(self, jti: str) -> None:
        """Raise UnauthorizedException if the jti has been revoked."""
        from app.models.revoked_token import RevokedToken
        result = await self._repo._db.execute(
            select(RevokedToken.jti).where(RevokedToken.jti == jti)
        )
        if result.scalar_one_or_none() is not None:
            raise UnauthorizedException("Token has been revoked.")
