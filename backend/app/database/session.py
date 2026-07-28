import time as _time
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from app.config.settings import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Engine ────────────────────────────────────────────────────────────────────
_settings = get_settings()
engine: AsyncEngine = create_async_engine(
    _settings.database_url,
    pool_size=_settings.database_pool_size,
    max_overflow=_settings.database_max_overflow,
    pool_pre_ping=True,          # Verify connections before use
    pool_recycle=3600,           # Recycle connections every 1 hour
    echo=_settings.debug,         # Log SQL only in debug mode
)

# ── Session Factory ───────────────────────────────────────────────────────────
SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,      # Prevent lazy-load errors after commit
    autoflush=False,
    autocommit=False,
)


# ── Declarative Base ──────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    """All SQLAlchemy models inherit from this base."""
    pass


# ── Dependency Injection ──────────────────────────────────────────────────────
async def get_db() -> AsyncSession:
    """
    FastAPI dependency that yields a database session per request.
    Automatically commits on success and rolls back on exception.
    """
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_db_connection() -> bool:
    """Health-check helper — returns True if the database is reachable.
    Result is cached for 5 seconds to avoid exhausting the connection pool
    under aggressive health-check polling.
    """
    now = _time.monotonic()
    if now - _health_cache["ts"] < 5.0:
        return _health_cache["ok"]
    try:
        async with engine.connect() as conn:
            await conn.execute(__import__("sqlalchemy").text("SELECT 1"))
        _health_cache["ok"] = True
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)
        _health_cache["ok"] = False
    _health_cache["ts"] = _time.monotonic()
    return _health_cache["ok"]


_health_cache: dict = {"ok": False, "ts": 0.0}
