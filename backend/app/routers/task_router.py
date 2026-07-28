"""
routers/task_router.py

Task management endpoints. All routes require JWT authentication.
Tasks are always scoped under a goal via the goal_id query parameter.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskListParams
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.task_service import TaskService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _svc(db: AsyncSession = Depends(get_db)) -> TaskService:
    return TaskService(db)


@router.post(
    "",
    response_model=APIResponse[TaskResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new task",
)
async def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_active_user),
    svc: TaskService = Depends(_svc),
) -> APIResponse[TaskResponse]:
    """
    Create a task within a goal.

    - `goal_id` must reference a goal in a project owned by the authenticated user
    - `end_time` cannot exceed the parent goal's deadline
    - `estimated_hours` must be >= 0
    - `end_time` must be after `start_time`
    """
    result = await svc.create_task(current_user.id, payload)
    return APIResponse(message="Task created successfully.", data=result)


@router.get(
    "",
    response_model=PaginatedResponse[TaskResponse],
    status_code=status.HTTP_200_OK,
    summary="List tasks for a goal",
)
async def list_tasks(
    goal_id: str = Query(..., description="Parent goal ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    sort_by: Literal["created_at", "updated_at", "priority", "start_time"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    current_user: User = Depends(get_current_active_user),
    svc: TaskService = Depends(_svc),
) -> PaginatedResponse[TaskResponse]:
    """
    List all tasks for a goal with pagination, filtering, and sorting.

    **Status values:** pending | in_progress | completed | blocked | cancelled
    **Priority values:** low | medium | high | critical
    """
    params = TaskListParams(
        page=page, page_size=page_size, status=status,
        priority=priority, search=search, sort_by=sort_by, sort_order=sort_order,
    )
    return await svc.list_tasks(goal_id, current_user.id, params)


@router.get(
    "/{task_id}",
    response_model=APIResponse[TaskResponse],
    status_code=status.HTTP_200_OK,
    summary="Get a task by ID",
)
async def get_task(
    task_id: str,
    goal_id: str = Query(..., description="Parent goal ID"),
    current_user: User = Depends(get_current_active_user),
    svc: TaskService = Depends(_svc),
) -> APIResponse[TaskResponse]:
    """Retrieve a single task. Returns 404 if not found or not accessible."""
    result = await svc.get_task(task_id, goal_id, current_user.id)
    return APIResponse(message="Task retrieved successfully.", data=result)


@router.patch(
    "/{task_id}",
    response_model=APIResponse[TaskResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a task",
)
async def update_task(
    task_id: str,
    payload: TaskUpdate,
    goal_id: str = Query(..., description="Parent goal ID"),
    current_user: User = Depends(get_current_active_user),
    svc: TaskService = Depends(_svc),
) -> APIResponse[TaskResponse]:
    """
    Partially update a task. All fields are optional (PATCH semantics).

    **Valid status transitions:**
    - `pending` → `in_progress`, `cancelled`
    - `in_progress` → `completed`, `blocked`, `cancelled`
    - `blocked` → `in_progress`, `cancelled`
    - `completed` → *(terminal)*
    - `cancelled` → *(terminal)*
    """
    result = await svc.update_task(task_id, goal_id, current_user.id, payload)
    return APIResponse(message="Task updated successfully.", data=result)


@router.delete(
    "/{task_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a task",
)
async def delete_task(
    task_id: str,
    goal_id: str = Query(..., description="Parent goal ID"),
    current_user: User = Depends(get_current_active_user),
    svc: TaskService = Depends(_svc),
) -> MessageResponse:
    """
    Permanently delete a task and all its dependencies.
    Work sessions and progress logs are also removed (cascade).
    """
    await svc.delete_task(task_id, goal_id, current_user.id)
    return MessageResponse(message="Task deleted successfully.")
