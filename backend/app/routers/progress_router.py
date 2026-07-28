"""
routers/progress_router.py

Progress log management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.progress import ProgressLogCreate, ProgressLogResponse, TaskProgressSummary
from app.schemas.common import APIResponse
from app.services.progress_service import ProgressService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/progress", tags=["Progress"])


def _svc(db: AsyncSession = Depends(get_db)) -> ProgressService:
    return ProgressService(db)


@router.post(
    "",
    response_model=APIResponse[ProgressLogResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Log task progress",
)
async def log_progress(
    payload: ProgressLogCreate,
    current_user: User = Depends(get_current_active_user),
    svc: ProgressService = Depends(_svc),
) -> APIResponse[ProgressLogResponse]:
    """
    Record a progress snapshot for a task.

    **Auto status transitions:**
    - `0%` → task status set to `pending`
    - `1–99%` → task status set to `in_progress`
    - `100%` → task status set to `completed`

    Progress logs are append-only — they cannot be edited or deleted.
    """
    result = await svc.log_progress(current_user.id, payload)
    return APIResponse(message="Progress logged successfully.", data=result)


@router.get(
    "/task/{task_id}",
    response_model=APIResponse[TaskProgressSummary],
    status_code=status.HTTP_200_OK,
    summary="Get progress history for a task",
)
async def get_task_progress(
    task_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: ProgressService = Depends(_svc),
) -> APIResponse[TaskProgressSummary]:
    """
    Retrieve the full progress history for a task.

    Returns:
    - `latest_percentage` — most recent completion percentage
    - `log_count` — total number of progress entries
    - `logs` — all progress snapshots in descending order
    """
    result = await svc.get_task_progress(task_id, current_user.id)
    return APIResponse(message="Task progress retrieved.", data=result)
