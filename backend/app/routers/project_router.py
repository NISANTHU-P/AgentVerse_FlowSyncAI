"""
routers/project_router.py

Project management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectListParams
)
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.project_service import ProjectService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/projects", tags=["Projects"])


def _svc(db: AsyncSession = Depends(get_db)) -> ProjectService:
    return ProjectService(db)


@router.post(
    "",
    response_model=APIResponse[ProjectResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new project",
)
async def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(get_current_active_user),
    svc: ProjectService = Depends(_svc),
) -> APIResponse[ProjectResponse]:
    """
    Create a new project for the authenticated user.

    - `title` is required (1–255 characters)
    - `deadline` must be a future timezone-aware datetime
    """
    result = await svc.create_project(current_user.id, payload)
    return APIResponse(message="Project created successfully.", data=result)


@router.get(
    "",
    response_model=PaginatedResponse[ProjectResponse],
    status_code=status.HTTP_200_OK,
    summary="List all projects",
)
async def list_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    sort_by: Literal["created_at", "updated_at", "deadline", "title"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    current_user: User = Depends(get_current_active_user),
    svc: ProjectService = Depends(_svc),
) -> PaginatedResponse[ProjectResponse]:
    """
    List all projects for the authenticated user with pagination, filtering, and sorting.

    **Filters:** `status` (active | completed | archived | on_hold), `search` (title)
    **Sort:** `created_at`, `updated_at`, `deadline`, `title`
    """
    params = ProjectListParams(
        page=page, page_size=page_size, status=status,
        search=search, sort_by=sort_by, sort_order=sort_order,
    )
    return await svc.list_projects(current_user.id, params)


@router.get(
    "/{project_id}",
    response_model=APIResponse[ProjectResponse],
    status_code=status.HTTP_200_OK,
    summary="Get a project by ID",
)
async def get_project(
    project_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: ProjectService = Depends(_svc),
) -> APIResponse[ProjectResponse]:
    """Retrieve a single project. Returns 404 if not found or not owned by the user."""
    result = await svc.get_project(project_id, current_user.id)
    return APIResponse(message="Project retrieved successfully.", data=result)


@router.patch(
    "/{project_id}",
    response_model=APIResponse[ProjectResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a project",
)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    current_user: User = Depends(get_current_active_user),
    svc: ProjectService = Depends(_svc),
) -> APIResponse[ProjectResponse]:
    """
    Partially update a project. All fields are optional (PATCH semantics).

    **Status transitions:**
    - `active` → `completed`, `archived`, `on_hold`
    - `on_hold` → `active`, `archived`
    - `completed` → `archived`
    - `archived` → *(terminal — no further transitions)*
    """
    result = await svc.update_project(project_id, current_user.id, payload)
    return APIResponse(message="Project updated successfully.", data=result)


@router.delete(
    "/{project_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Archive (soft-delete) a project",
)
async def delete_project(
    project_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: ProjectService = Depends(_svc),
) -> MessageResponse:
    """
    Soft-delete a project by archiving it.
    All associated goals and tasks are cancelled.
    No data is permanently deleted.
    """
    await svc.delete_project(project_id, current_user.id)
    return MessageResponse(message="Project archived successfully.")
