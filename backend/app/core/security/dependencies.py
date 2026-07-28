"""
core/security/dependencies.py

FastAPI dependency functions for authentication.

get_current_user   — Validates access token, returns active User ORM object.
                     Inject into any protected route.

get_current_active_user — Same as above but also checks is_active=True.
                          Use this for all standard protected endpoints.

Usage in a router:
    @router.get("/me")
    async def get_me(current_user: User = Depends(get_current_active_user)):
        ...
"""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security.jwt import decode_token
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.database.session import get_db
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Extract and validate the Bearer access token from the Authorization header.
    Fetches the corresponding User from the database.

    Raises UnauthorizedException if:
      - No Authorization header is present
      - Token is invalid, expired, or wrong type
      - User does not exist in the database
    """
    if credentials is None:
        raise UnauthorizedException("Authorization header is missing.")

    payload = decode_token(credentials.credentials, expected_type="access")

    # Inline import avoids circular dependency with repositories
    from app.repositories.user_repository import UserRepository
    repo = UserRepository(db)
    user = await repo.get_by_id(payload.sub)

    if user is None:
        raise UnauthorizedException("User account not found.")

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Extends get_current_user by enforcing is_active=True.
    Raises ForbiddenException for deactivated accounts.
    """
    if not current_user.is_active:
        raise ForbiddenException("Your account has been deactivated.")
    return current_user
