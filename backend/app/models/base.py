import uuid
from datetime import datetime, timezone
from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """
    Project-wide declarative base.
    Imported by every model and by Alembic's env.py.
    """
    pass


class TimestampMixin:
    """
    Reusable mixin that adds created_at / updated_at to any model.
    Both columns are timezone-aware UTC datetimes.
    """
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    """
    Reusable mixin that adds a UUID string primary key.
    Using String(36) keeps the UUID portable across all PostgreSQL versions
    and avoids the need for the uuid-ossp extension.
    """
    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=_new_uuid,
        nullable=False,
    )
