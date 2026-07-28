"""
repositories/user_repository.py

Data access layer for the User entity.

Repository pattern responsibilities:
  - All SQL lives here — never in services or routers.
  - Returns ORM model instances or None — never raises HTTP exceptions.
  - Services decide what to do with None (raise 404, raise 409, etc.).
  - Every method is async to match the SQLAlchemy 2.0 async engine.

Injected via FastAPI's Depends() in services:
    repo = UserRepository(db)
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.revoked_token import RevokedToken
from app.core.logging import get_logger

logger = get_logger(__name__)


class UserRepository:
    """Encapsulates all database operations for the User model."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read Operations ───────────────────────────────────────────────────────

    async def is_jti_revoked(self, jti: str) -> bool:
        """Return True if the given JWT ID has been revoked."""
        result = await self._db.execute(
            select(RevokedToken.jti).where(RevokedToken.jti == jti)
        )
        return result.scalar_one_or_none() is not None

    async def get_by_id(self, user_id: str) -> User | None:
        """Fetch a user by primary key. Returns None if not found."""
        result = await self._db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """
        Fetch a user by email address (case-insensitive).
        Used during login and registration uniqueness checks.
        """
        result = await self._db.execute(
            select(User).where(User.email == email.lower().strip())
        )
        return result.scalar_one_or_none()

    async def email_exists(self, email: str) -> bool:
        """
        Lightweight existence check — does not load the full User row.
        Used during registration to detect duplicates before hashing.
        """
        result = await self._db.execute(
            select(User.id).where(User.email == email.lower().strip())
        )
        return result.scalar_one_or_none() is not None

    # ── Write Operations ──────────────────────────────────────────────────────

    async def create(
        self,
        full_name: str,
        email: str,
        hashed_password: str,
        timezone: str = "UTC",
    ) -> User:
        """
        Persist a new user row.
        Email is normalized to lowercase before storage.
        The session is flushed (not committed) — the caller's transaction
        controls the final commit.
        """
        user = User(
            full_name=full_name,
            email=email.lower().strip(),
            hashed_password=hashed_password,
            timezone=timezone,
            is_active=True,
            is_verified=False,
        )
        self._db.add(user)
        await self._db.flush()
        await self._db.refresh(user)
        logger.info("Created user id=%s", user.id)
        return user

    async def update_profile(
        self,
        user_id: str,
        full_name: str | None = None,
        timezone: str | None = None,
    ) -> User | None:
        """
        Update mutable profile fields.
        Only non-None values are applied — safe for partial PATCH requests.
        Returns the updated User or None if not found.
        """
        updates: dict = {}
        if full_name is not None:
            updates["full_name"] = full_name
        if timezone is not None:
            updates["timezone"] = timezone

        if not updates:
            return await self.get_by_id(user_id)

        await self._db.execute(
            update(User).where(User.id == user_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(user_id)

    async def update_password(
        self,
        user_id: str,
        new_hashed_password: str,
    ) -> bool:
        """
        Replace the stored password hash.
        Returns True on success, False if user not found.
        """
        result = await self._db.execute(
            update(User)
            .where(User.id == user_id)
            .values(hashed_password=new_hashed_password)
        )
        await self._db.flush()
        return result.rowcount > 0

    async def set_active(self, user_id: str, is_active: bool) -> bool:
        """
        Activate or deactivate a user account.
        Returns True on success, False if user not found.
        """
        result = await self._db.execute(
            update(User)
            .where(User.id == user_id)
            .values(is_active=is_active)
        )
        await self._db.flush()
        return result.rowcount > 0

    async def set_verified(self, user_id: str) -> bool:
        """
        Mark a user's email as verified.
        Returns True on success, False if user not found.
        """
        result = await self._db.execute(
            update(User)
            .where(User.id == user_id)
            .values(is_verified=True)
        )
        await self._db.flush()
        return result.rowcount > 0
