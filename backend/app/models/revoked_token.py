"""
models/revoked_token.py

Stores revoked JWT jti values so that logout is enforced server-side.

A token whose jti appears in this table is rejected even if its
cryptographic signature and expiry are still valid.

Cleanup: rows whose expires_at is in the past can be deleted by a
scheduled job or a startup sweep — they are no longer needed once
the token's natural expiry has passed.
"""

from datetime import datetime
from sqlalchemy import String, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, _utc_now


class RevokedToken(Base):
    """One row per revoked JWT (identified by its jti claim)."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    # Natural expiry of the original token — used for cleanup queries.
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        Index("ix_revoked_tokens_expires_at", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<RevokedToken jti={self.jti!r} user={self.user_id!r}>"
