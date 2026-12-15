"""User accounts."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


class User(TimestampMixin, SoftDeleteMixin, Base):
    """A person who signs in to the merged app."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # openGym has an owner above the admins: the first account, and the only
    # one that may appoint admins or delete them.
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # A trainer without a gym (openGym's "free trainer"): only these may hand out a
    # private invitation code. An owner appoints them, as openGym's admin does.
    is_trainer: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    # A one-time code an admin hands to someone locked out (openGym's
    # password-reset and recovery screens). Stored hashed, never in the clear.
    recovery_code_hash: Mapped[str | None] = mapped_column(String(64))
    recovery_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Body weight is the one health value the training side needs on day one:
    # bodyweight exercises and volume totals use it.
    body_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    weight_unit: Mapped[str] = mapped_column(String(4), default="kg", nullable=False)
    week_start: Mapped[str] = mapped_column(String(6), default="monday", nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
