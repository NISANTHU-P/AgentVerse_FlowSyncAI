"""
routers/goal_router.py

Goal management endpoints. All routes require JWT authentication.
Goals are always scoped under a project via the project_id query parameter.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.goal import GoalCreate, GoalUpdate, GoalResponse, GoalListParams
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.goal_service import GoalService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/goals", tags=["Goals"])


def _svc(db: AsyncSession = Depends(get_db)) -> GoalService:
    return GoalService(db)


@router.post(
    "",
    response_model=APIResponse[GoalResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new goal",
)
async def create_goal(
    payload: GoalCreate,
    current_user: User = Depends(get_current_active_user),
    svc: GoalService = Depends(_svc),
) -> APIResponse[GoalResponse]:
    """
    Create a goal within a project.

    - `project_id` must reference a project owned by the authenticated user
    - `deadline` cannot exceed the parent project's deadline
    - `priority`: low | medium | high | critical
    """
    result = await svc.create_goal(current_user.id, payload)
    return APIResponse(message="Goal created successfully.", data=result)


@router.get(
    "",
    response_model=PaginatedResponse[GoalResponse],
    status_code=status.HTTP_200_OK,
    summary="List goals for a project",
)
async def list_goals(
    project_id: str = Query(..., description="Parent project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    sort_by: Literal["created_at", "updated_at", "deadline", "priority"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    current_user: User = Depends(get_current_active_user),
    svc: GoalService = Depends(_svc),
) -> PaginatedResponse[GoalResponse]:
    """
    List all goals for a project with pagination, filtering, and sorting.

    **Filters:** `status`, `priority`, `search` (title)
    """
    params = GoalListParams(
        page=page, page_size=page_size, status=status,
        priority=priority, search=search, sort_by=sort_by, sort_order=sort_order,
    )
    return await svc.list_goals(project_id, current_user.id, params)


@router.get(
    "/{goal_id}",
    response_model=APIResponse[GoalResponse],
    status_code=status.HTTP_200_OK,
    summary="Get a goal by ID",
)
async def get_goal(
    goal_id: str,
    project_id: str = Query(..., description="Parent project ID"),
    current_user: User = Depends(get_current_active_user),
    svc: GoalService = Depends(_svc),
) -> APIResponse[GoalResponse]:
    """Retrieve a single goal. Returns 404 if not found or not accessible."""
    result = await svc.get_goal(goal_id, project_id, current_user.id)
    return APIResponse(message="Goal retrieved successfully.", data=result)


@router.patch(
    "/{goal_id}",
    response_model=APIResponse[GoalResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a goal",
)
async def update_goal(
    goal_id: str,
    payload: GoalUpdate,
    project_id: str = Query(..., description="Parent project ID"),
    current_user: User = Depends(get_current_active_user),
    svc: GoalService = Depends(_svc),
) -> APIResponse[GoalResponse]:
    """Partially update a goal. All fields are optional (PATCH semantics)."""
    result = await svc.update_goal(goal_id, project_id, current_user.id, payload)
    return APIResponse(message="Goal updated successfully.", data=result)


@router.delete(
    "/{goal_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a goal",
)
async def delete_goal(
    goal_id: str,
    project_id: str = Query(..., description="Parent project ID"),
    current_user: User = Depends(get_current_active_user),
    svc: GoalService = Depends(_svc),
) -> MessageResponse:
    """
    Delete a goal. Associated tasks are cancelled but NOT deleted.
    Task history (work sessions, progress logs) is preserved for analytics.
    """
    await svc.delete_goal(goal_id, project_id, current_user.id)
    return MessageResponse(message="Goal deleted and associated tasks cancelled.")
