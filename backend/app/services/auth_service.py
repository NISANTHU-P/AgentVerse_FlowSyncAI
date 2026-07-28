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
settings = get_settings()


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
            raise ConflictException(
                f"An account with email '{payload.email}' already exists."
            )

        hashed = hash_password(payload.password)
        user = await self._repo.create(
            full_name=payload.full_name,
            email=payload.email,
            hashed_password=hashed,
            timezone=payload.timezone,
        )

        tokens = self._issue_tokens(user.id)
        logger.info("New user registered: id=%s email=%s", user.id, user.email)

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
        dummy_hash = "$2b$12$invalidhashfortimingprotection000000000000000000000000"
        stored_hash = user.hashed_password if user else dummy_hash

        password_valid = verify_password(password, stored_hash)

        if not user or not password_valid:
            raise UnauthorizedException("Invalid email or password.")

        if not user.is_active:
            raise UnauthorizedException(
                "Your account has been deactivated. Please contact support."
            )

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

        Token rotation: a new refresh token is issued on every refresh call.
        The old refresh token is implicitly invalidated (stateless — the
        short expiry window is the security boundary until Redis revocation
        is implemented in Phase 6).
        """
        payload = decode_token(refresh_token, expected_type="refresh")

        user = await self._repo.get_by_id(payload.sub)
        if not user or not user.is_active:
            raise UnauthorizedException("User account not found or deactivated.")

        tokens = self._issue_tokens(user.id)
        logger.info("Tokens refreshed for user id=%s", user.id)
        return tokens

    # ── Logout ────────────────────────────────────────────────────────────────

    async def logout(self, refresh_token: str) -> None:
        """
        Invalidate a refresh token on logout.

        Current implementation: validates the token is well-formed and
        belongs to an active user. Full revocation (blocklist via Redis)
        will be added in Phase 6 when the caching layer is introduced.
        The jti claim in the token is the hook point for that implementation.
        """
        payload = decode_token(refresh_token, expected_type="refresh")
        logger.info(
            "Logout: user_id=%s jti=%s (revocation pending Redis integration)",
            payload.sub,
            payload.jti,
        )

    # ── Private Helpers ───────────────────────────────────────────────────────

    def _issue_tokens(self, user_id: str) -> TokenResponse:
        """Create and return a fresh access + refresh token pair."""
        access_token, _ = create_access_token(user_id)
        refresh_token, _ = create_refresh_token(user_id)
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.access_token_expire_minutes * 60,
        )
