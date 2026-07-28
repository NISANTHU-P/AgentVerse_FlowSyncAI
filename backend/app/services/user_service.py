"""
services/user_service.py

User management business logic for FlowSync AI.

Responsibilities:
  - Fetch user profile
  - Update profile fields
  - Change password (with current password verification)
  - Deactivate account

This service is intentionally separate from AuthService:
  - AuthService handles token lifecycle (stateless auth operations)
  - UserService handles user entity mutations (stateful user operations)
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.user_repository import UserRepository
from app.schemas.user import UserResponse, UserUpdate, PasswordChange
from app.core.security.password import hash_password, verify_password
from app.core.exceptions import NotFoundException, UnauthorizedException
from app.core.logging import get_logger

logger = get_logger(__name__)


class UserService:
    """Handles all user profile and account management operations."""

    def __init__(self, db: AsyncSession) -> None:
        self._repo = UserRepository(db)

    # ── Profile ───────────────────────────────────────────────────────────────

    async def get_profile(self, user_id: str) -> UserResponse:
        """
        Fetch the public profile of a user by ID.
        Raises NotFoundException if the user does not exist.
        """
        user = await self._repo.get_by_id(user_id)
        if not user:
            raise NotFoundException("User", user_id)
        return UserResponse.model_validate(user)

    async def update_profile(
        self,
        user_id: str,
        payload: UserUpdate,
    ) -> UserResponse:
        """
        Apply partial profile updates.
        Only fields explicitly provided in the payload are changed.
        Raises NotFoundException if the user does not exist.
        """
        user = await self._repo.update_profile(
            user_id=user_id,
            full_name=payload.full_name,
            timezone=payload.timezone,
        )
        if not user:
            raise NotFoundException("User", user_id)

        logger.info("Profile updated for user id=%s", user_id)
        return UserResponse.model_validate(user)

    # ── Password ──────────────────────────────────────────────────────────────

    async def change_password(
        self,
        user_id: str,
        payload: PasswordChange,
    ) -> None:
        """
        Change a user's password after verifying the current one.

        Flow:
          1. Fetch user (must exist and be active)
          2. Verify current_password against stored hash
          3. Hash new_password
          4. Persist new hash

        Raises UnauthorizedException if current_password is wrong.
        new_password == current_password is allowed (idempotent).
        """
        user = await self._repo.get_by_id(user_id)
        if not user:
            raise NotFoundException("User", user_id)

        if not verify_password(payload.current_password, user.hashed_password):
            raise UnauthorizedException("Current password is incorrect.")

        new_hash = hash_password(payload.new_password)
        await self._repo.update_password(user_id, new_hash)
        logger.info("Password changed for user id=%s", user_id)

    # ── Account Lifecycle ─────────────────────────────────────────────────────

    async def deactivate_account(self, user_id: str) -> None:
        """
        Soft-deactivate a user account.
        The user row is retained for audit purposes — no hard delete.
        Subsequent login attempts will be rejected by AuthService.
        """
        success = await self._repo.set_active(user_id, is_active=False)
        if not success:
            raise NotFoundException("User", user_id)
        logger.info("Account deactivated for user id=%s", user_id)
