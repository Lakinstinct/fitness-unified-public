"""Gear: the shoes and the bike, and how far they have gone.

Endurain tracks gear as a first-class thing: a pair of shoes or a bike, bought on a
date, retired after so many kilometres, and every activity counted against it. That
is the one Endurain feature a runner misses first, because "when do I replace these
shoes" is a question the data already answers.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


class Gear(TimestampMixin, SoftDeleteMixin, Base):
    """One pair of shoes, one bike, or anything else an activity is done with."""

    __tablename__ = "gear"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Endurain's own vocabulary: shoes, bike, other.
    kind: Mapped[str] = mapped_column(String(16), default="other", nullable=False)
    brand: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(80))
    purchased_on: Mapped[date | None] = mapped_column(Date)
    # When the user put it away, and what they expect to get out of it first.
    retired_on: Mapped[date | None] = mapped_column(Date)
    expected_distance_m: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    initial_distance_m: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)


class ActivityGear(TimestampMixin, Base):
    """Which gear an activity was done with.

    A join table rather than a column on the activity, because an activity can
    legitimately be attributed to one pair of shoes and one bike at once (a brick
    session), and because removing gear must not delete the activity.
    """

    __tablename__ = "activity_gear"

    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), primary_key=True
    )
    gear_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("gear.id", ondelete="CASCADE"), primary_key=True, index=True
    )
