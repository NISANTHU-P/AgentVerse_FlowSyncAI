from app.routers.auth_router import router as auth_router
from app.routers.user_router import router as user_router
from app.routers.project_router import router as project_router
from app.routers.goal_router import router as goal_router
from app.routers.task_router import router as task_router
from app.routers.dependency_router import router as dependency_router
from app.routers.schedule_router import router as schedule_router
from app.routers.calendar_router import router as calendar_router
from app.routers.work_session_router import router as work_session_router
from app.routers.notification_router import router as notification_router
from app.routers.progress_router import router as progress_router

__all__ = [
    "auth_router",
    "user_router",
    "project_router",
    "goal_router",
    "task_router",
    "dependency_router",
    "schedule_router",
    "calendar_router",
    "work_session_router",
    "notification_router",
    "progress_router",
]
