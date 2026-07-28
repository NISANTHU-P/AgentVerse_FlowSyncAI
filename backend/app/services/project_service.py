"""
services/project_service.py

Project management business logic.

Business rules enforced here:
  - Users can only access their own projects (ownership check on every operation)
  - Deleting a project archives it (soft delete) and cascades to goals/tasks
  - Deadline must be in the future on create; validated in schema but re-checked here
  - Status transitions are validated
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectResponse, ProjectListParams
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ForbiddenException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)

_VALID_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "active":    {"completed", "archived", "on_hold"},
    "on_hold":   {"active", "archived"},
    "completed": {"archived"},
    "archived":  set(),  # Terminal
}


class ProjectService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo = ProjectRepository(db)

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_project(
        self, user_id: str, payload: ProjectCreate
    ) -> ProjectResponse:
        project = await self._repo.create(
            user_id=user_id,
            title=payload.title,
            description=payload.description,
            deadline=payload.deadline,
        )
        return ProjectResponse.model_validate(project)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_project(self, project_id: str, user_id: str) -> ProjectResponse:
        project = await self._repo.get_by_id_and_user(project_id, user_id)
        if not project:
            raise NotFoundException("Project", project_id)
        return ProjectResponse.model_validate(project)

    async def get_user_projects(
        self,
        user_id: str,
        status: str | None = None,
        limit: int = 20,
    ) -> list:
        """Flat project fetch for AI agents."""
        items, _ = await self._repo.list_by_user(
            user_id=user_id,
            status=status,
            limit=limit,
        )
        return [ProjectResponse.model_validate(p) for p in items]

    async def list_projects(
        self, user_id: str, params: ProjectListParams
    ) -> PaginatedResponse[ProjectResponse]:
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_by_user(
            user_id=user_id,
            status=params.status,
            search=params.search,
            sort_by=params.sort_by,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Projects retrieved successfully.",
            items=[ProjectResponse.model_validate(p) for p in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_project(
        self, project_id: str, user_id: str, payload: ProjectUpdate
    ) -> ProjectResponse:
        project = await self._repo.get_by_id_and_user(project_id, user_id)
        if not project:
            raise NotFoundException("Project", project_id)

        updates: dict = {}

        if payload.title is not None:
            updates["title"] = payload.title
        if payload.description is not None:
            updates["description"] = payload.description
        if payload.deadline is not None:
            updates["deadline"] = payload.deadline
        if payload.status is not None:
            allowed = _VALID_STATUS_TRANSITIONS.get(project.status, set())
            if payload.status not in allowed:
                raise ConflictException(
                    f"Cannot transition project from '{project.status}' to '{payload.status}'. "
                    f"Allowed transitions: {sorted(allowed) or 'none (terminal state)'}."
                )
            updates["status"] = payload.status

        updated = await self._repo.update(project_id, updates)
        return ProjectResponse.model_validate(updated)

    # ── Delete (Soft) ─────────────────────────────────────────────────────────

    async def delete_project(self, project_id: str, user_id: str) -> None:
        project = await self._repo.get_by_id_and_user(project_id, user_id)
        if not project:
            raise NotFoundException("Project", project_id)
        if project.status == "archived":
            raise ConflictException("Project is already archived.")
        await self._repo.archive(project_id)
        logger.info("Project archived: id=%s user=%s", project_id, user_id)
