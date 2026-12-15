"""Goals: how far, how long, how often, by week, month or year.

Endurain's goals are intervals with a target: 40 km a week, 12 hours a month, four
runs a week. They are stored as a target and a period, never as a running total,
because a total written down goes stale the moment an activity is edited.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


class Goal(TimestampMixin, SoftDeleteMixin, Base):
    """One target for one period."""

    __tablename__ = "goals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # What is being counted: distance (m), duration (s), count (activities), elevation (m).
    metric: Mapped[str] = mapped_column(String(16), nullable=False)
    # week, month or year, counted from the user's own week start.
    period: Mapped[str] = mapped_column(String(8), default="week", nullable=False)
    target: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    # Empty means every activity counts; otherwise only this type does.
    activity_type: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
