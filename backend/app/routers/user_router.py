"""
routers/user_router.py

User profile and account management endpoints for FlowSync AI.

All routes require a valid access token via get_current_active_user.
No route performs database operations directly — all logic is in UserService.

Endpoints:
  GET    /users/me              — Get current user profile
  PATCH  /users/me              — Update profile fields
  POST   /users/me/password     — Change password
  DELETE /users/me              — Deactivate account
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse, UserUpdate, PasswordChange
from app.schemas.common import APIResponse, MessageResponse
from app.services.user_service import UserService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/users", tags=["Users"])


def _user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)


@router.get(
    "/me",
    response_model=APIResponse[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="Get current user profile",
    responses={
        200: {"description": "User profile returned"},
        401: {"description": "Not authenticated"},
    },
)
async def get_me(
    current_user: User = Depends(get_current_active_user),
    service: UserService = Depends(_user_service),
) -> APIResponse[UserResponse]:
    """
    Return the authenticated user's profile.

    Requires a valid Bearer access token in the Authorization header.
    """
    profile = await service.get_profile(current_user.id)
    return APIResponse(message="Profile retrieved successfully.", data=profile)


@router.patch(
    "/me",
    response_model=APIResponse[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="Update user profile",
    responses={
        200: {"description": "Profile updated"},
        401: {"description": "Not authenticated"},
        422: {"description": "Validation error"},
    },
)
async def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    service: UserService = Depends(_user_service),
) -> APIResponse[UserResponse]:
    """
    Update the authenticated user's profile.

    All fields are optional — only provided fields are updated (PATCH semantics).

    **Updatable fields:**
    - `full_name` — Display name (2–150 characters)
    - `timezone` — IANA timezone string (e.g., `America/New_York`)
    """
    updated = await service.update_profile(current_user.id, payload)
    return APIResponse(message="Profile updated successfully.", data=updated)


@router.post(
    "/me/password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change password",
    responses={
        200: {"description": "Password changed"},
        401: {"description": "Current password incorrect or not authenticated"},
        422: {"description": "Validation error"},
    },
)
async def change_password(
    payload: PasswordChange,
    current_user: User = Depends(get_current_active_user),
    service: UserService = Depends(_user_service),
) -> MessageResponse:
    """
    Change the authenticated user's password.

    Requires the current password for verification.
    The new password must meet the same strength requirements as registration.
    All existing sessions remain valid — log out manually if needed.
    """
    await service.change_password(current_user.id, payload)
    return MessageResponse(message="Password changed successfully.")


@router.delete(
    "/me",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Deactivate account",
    responses={
        200: {"description": "Account deactivated"},
        401: {"description": "Not authenticated"},
    },
)
async def deactivate_account(
    current_user: User = Depends(get_current_active_user),
    service: UserService = Depends(_user_service),
) -> MessageResponse:
    """
    Soft-deactivate the authenticated user's account.

    The account is marked inactive — no data is deleted.
    Subsequent login attempts will be rejected.
    Contact support to reactivate.
    """
    await service.deactivate_account(current_user.id)
    return MessageResponse(message="Account deactivated successfully.")
