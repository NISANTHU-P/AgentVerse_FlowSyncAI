"""
routers/auth_router.py

Authentication endpoints for FlowSync AI.

All routes are thin — they validate input via Pydantic, delegate to
AuthService, and return a consistent APIResponse envelope.
No business logic lives here.

Endpoints:
  POST /auth/register   — Create account + receive tokens
  POST /auth/login      — Authenticate + receive tokens
  POST /auth/refresh    — Exchange refresh token for new token pair
  POST /auth/logout     — Invalidate refresh token
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    LogoutRequest,
    TokenResponse,
    AuthResponse,
)
from app.schemas.user import UserCreate
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _auth_service(db: AsyncSession = Depends(get_db)) -> AuthService:
    return AuthService(db)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    responses={
        201: {"description": "Account created successfully"},
        409: {"description": "Email already registered"},
        422: {"description": "Validation error"},
    },
)
async def register(
    payload: UserCreate,
    service: AuthService = Depends(_auth_service),
) -> AuthResponse:
    """
    Create a new FlowSync AI account.

    **Password requirements:**
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    - At least one special character

    Returns an access token, refresh token, and the created user profile.
    """
    return await service.register(payload)


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Login with email and password",
    responses={
        200: {"description": "Login successful"},
        401: {"description": "Invalid credentials or deactivated account"},
    },
)
async def login(
    payload: LoginRequest,
    service: AuthService = Depends(_auth_service),
) -> AuthResponse:
    """
    Authenticate with email and password.

    Returns an access token (30 min TTL) and a refresh token (7 day TTL).
    Store the refresh token securely — it is used to obtain new access tokens.
    """
    return await service.login(payload.email, payload.password)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh access token",
    responses={
        200: {"description": "New token pair issued"},
        401: {"description": "Invalid or expired refresh token"},
    },
)
async def refresh(
    payload: RefreshRequest,
    service: AuthService = Depends(_auth_service),
) -> TokenResponse:
    """
    Exchange a valid refresh token for a new access + refresh token pair.

    Token rotation is applied — the old refresh token should be discarded
    after calling this endpoint.
    """
    return await service.refresh_tokens(payload.refresh_token)


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Logout and invalidate refresh token",
    responses={
        200: {"description": "Logged out successfully"},
        401: {"description": "Invalid refresh token"},
    },
)
async def logout(
    payload: LogoutRequest,
    service: AuthService = Depends(_auth_service),
) -> MessageResponse:
    """
    Invalidate the provided refresh token.

    The access token will expire naturally based on its TTL.
    Full server-side revocation (Redis blocklist) will be available in a future release.
    """
    await service.logout(payload.refresh_token)
    return MessageResponse(message="Logged out successfully.")
