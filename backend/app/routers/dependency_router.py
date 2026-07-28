"""
routers/dependency_router.py

Task dependency management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.dependency import DependencyCreate, DependencyResponse, DependencyGraphResponse
from app.schemas.common import APIResponse, MessageResponse
from app.services.dependency_service import DependencyService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/dependencies", tags=["Task Dependencies"])


def _svc(db: AsyncSession = Depends(get_db)) -> DependencyService:
    return DependencyService(db)


@router.post(
    "",
    response_model=APIResponse[DependencyResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a task dependency",
)
async def create_dependency(
    payload: DependencyCreate,
    current_user: User = Depends(get_current_active_user),
    svc: DependencyService = Depends(_svc),
) -> APIResponse[DependencyResponse]:
    """
    Declare that `task_id` cannot start until `depends_on_task_id` is completed.

    **Validations:**
    - Both tasks must exist and belong to the authenticated user
    - Self-dependency is rejected
    - Duplicate edges are rejected
    - Circular dependencies are detected and rejected (BFS traversal)
    """
    result = await svc.create_dependency(current_user.id, payload)
    return APIResponse(message="Dependency created successfully.", data=result)


@router.get(
    "/task/{task_id}",
    response_model=APIResponse[DependencyGraphResponse],
    status_code=status.HTTP_200_OK,
    summary="Get dependency graph for a task",
)
async def get_task_dependencies(
    task_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: DependencyService = Depends(_svc),
) -> APIResponse[DependencyGraphResponse]:
    """
    Return the full dependency graph for a task:
    - `dependencies` — tasks this task depends on (must complete first)
    - `dependents` — tasks that depend on this task (blocked until this completes)
    """
    result = await svc.get_task_dependency_graph(task_id, current_user.id)
    return APIResponse(message="Dependency graph retrieved successfully.", data=result)


@router.delete(
    "/{dependency_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove a task dependency",
)
async def delete_dependency(
    dependency_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: DependencyService = Depends(_svc),
) -> MessageResponse:
    """
    Remove a dependency edge between two tasks.
    Only the owner of the tasks can remove their dependencies.
    """
    await svc.delete_dependency(dependency_id, current_user.id)
    return MessageResponse(message="Dependency removed successfully.")
