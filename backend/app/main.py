from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.config.settings import get_settings
from app.core.logging import setup_logging, get_logger
from app.core.exceptions import (
    FlowSyncException,
    flowsync_exception_handler,
    validation_exception_handler,
    sqlalchemy_exception_handler,
    unhandled_exception_handler,
)
from app.middleware.request_logging import RequestLoggingMiddleware
from app.database.session import check_db_connection
from app.utils.constants import API_V1_PREFIX

# ── Bootstrap logging before anything else ────────────────────────────────────
setup_logging()
logger = get_logger(__name__)
settings = get_settings()


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s [%s]", settings.app_name, settings.app_version, settings.environment)

    import app.agents  # noqa: F401 — triggers @registry.register() for all agents
    logger.info("Agent registry populated.")

    db_ok = await check_db_connection()
    if db_ok:
        logger.info("Database connection established.")
        # Purge expired revoked tokens at startup to keep the table bounded.
        # Tokens past their natural expiry can never be presented again, so
        # their revocation records are no longer needed.
        try:
            from app.database.session import SessionLocal
            from app.models.revoked_token import RevokedToken
            from sqlalchemy import delete
            from datetime import datetime, timezone
            async with SessionLocal() as session:
                result = await session.execute(
                    delete(RevokedToken).where(
                        RevokedToken.expires_at < datetime.now(tz=timezone.utc)
                    )
                )
                await session.commit()
                if result.rowcount:
                    logger.info(
                        "Purged %d expired revoked token(s) at startup.",
                        result.rowcount,
                    )
        except Exception as exc:
            logger.warning("Revoked token cleanup failed (non-fatal): %s", exc)
    else:
        logger.warning("Database is unreachable at startup — check DATABASE_URL.")

    yield

    logger.info("%s shutdown complete.", settings.app_name)


# ── Application Factory ───────────────────────────────────────────────────────
def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "FlowSync AI – A Multi-Agent Productivity Operating System. "
            "Powered by LangGraph, Gemini, and ChromaDB."
        ),
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Custom Middleware ─────────────────────────────────────────────────────
    app.add_middleware(RequestLoggingMiddleware)

    # ── Exception Handlers ────────────────────────────────────────────────────
    app.add_exception_handler(FlowSyncException, flowsync_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # ── Core Routes ───────────────────────────────────────────────────────────
    _register_core_routes(app)

    # ── Feature Routers ──────────────────────────────────────────────────────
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
    from app.routers.ai_router import router as ai_router
    from app.routers.ws_router import router as ws_router

    app.include_router(auth_router, prefix=API_V1_PREFIX)
    app.include_router(user_router, prefix=API_V1_PREFIX)
    app.include_router(project_router, prefix=API_V1_PREFIX)
    app.include_router(goal_router, prefix=API_V1_PREFIX)
    app.include_router(task_router, prefix=API_V1_PREFIX)
    app.include_router(dependency_router, prefix=API_V1_PREFIX)
    app.include_router(schedule_router, prefix=API_V1_PREFIX)
    app.include_router(calendar_router, prefix=API_V1_PREFIX)
    app.include_router(work_session_router, prefix=API_V1_PREFIX)
    app.include_router(notification_router, prefix=API_V1_PREFIX)
    app.include_router(progress_router, prefix=API_V1_PREFIX)
    app.include_router(ai_router, prefix=API_V1_PREFIX)
    app.include_router(ws_router, prefix=API_V1_PREFIX)

    return app


def _register_core_routes(app: FastAPI) -> None:
    @app.get("/", tags=["Root"], summary="API root")
    async def root():
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "status": "running",
            "docs": "/docs",
        }

    @app.get("/health", tags=["Health"], summary="Health check")
    async def health():
        db_ok = await check_db_connection()
        return {
            "status": "healthy" if db_ok else "degraded",
            "database": "connected" if db_ok else "unreachable",
            "version": settings.app_version,
        }


# ── Entry Point ───────────────────────────────────────────────────────────────
app = create_app()
