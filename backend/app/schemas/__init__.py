from app.schemas.user import (
    UserCreate, UserUpdate, UserResponse, UserInDB, PasswordChange
)
from app.schemas.auth import (
    LoginRequest, TokenResponse, AuthResponse,
    RefreshRequest, LogoutRequest, TokenPayload
)
from app.schemas.common import APIResponse, APIErrorResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectResponse, ProjectListParams
from app.schemas.goal import GoalCreate, GoalUpdate, GoalResponse, GoalListParams
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskListParams, VALID_TRANSITIONS
from app.schemas.dependency import DependencyCreate, DependencyResponse, DependencyGraphResponse
from app.schemas.schedule import (
    ScheduleBlockCreate, ScheduleBlockUpdate, ScheduleResponse,
    ScheduleListParams, ConflictInfo,
)
from app.schemas.calendar import (
    CalendarEventCreate, CalendarEventUpdate, CalendarEventResponse,
    CalendarListParams, CalendarConflict,
)
from app.schemas.work_session import (
    WorkSessionStart, WorkSessionEnd, WorkSessionResponse, WorkSessionHistoryParams,
)
from app.schemas.progress import ProgressLogCreate, ProgressLogResponse, TaskProgressSummary
from app.schemas.notification import (
    NotificationCreate, NotificationResponse,
    NotificationListParams, NotificationSummary,
)

__all__ = [
    # Auth & User
    "UserCreate", "UserUpdate", "UserResponse", "UserInDB", "PasswordChange",
    "LoginRequest", "TokenResponse", "AuthResponse",
    "RefreshRequest", "LogoutRequest", "TokenPayload",
    # Common
    "APIResponse", "APIErrorResponse", "MessageResponse", "PaginatedResponse",
    # Project Management
    "ProjectCreate", "ProjectUpdate", "ProjectResponse", "ProjectListParams",
    "GoalCreate", "GoalUpdate", "GoalResponse", "GoalListParams",
    "TaskCreate", "TaskUpdate", "TaskResponse", "TaskListParams", "VALID_TRANSITIONS",
    "DependencyCreate", "DependencyResponse", "DependencyGraphResponse",
    # Productivity Engine
    "ScheduleBlockCreate", "ScheduleBlockUpdate", "ScheduleResponse",
    "ScheduleListParams", "ConflictInfo",
    "CalendarEventCreate", "CalendarEventUpdate", "CalendarEventResponse",
    "CalendarListParams", "CalendarConflict",
    "WorkSessionStart", "WorkSessionEnd", "WorkSessionResponse", "WorkSessionHistoryParams",
    "ProgressLogCreate", "ProgressLogResponse", "TaskProgressSummary",
    "NotificationCreate", "NotificationResponse",
    "NotificationListParams", "NotificationSummary",
]
