"""Routines, planned sessions and the sets actually logged.

This is openGym's planning and training model carried into the merged schema:
a routine is a set of days, a day holds ordered exercises with targets, and a
logged workout is a session whose sets name the exercise they belong to. Every
row carries ``updated_at``/``deleted_at`` so a phone working offline can
reconcile against it.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


class Routine(TimestampMixin, SoftDeleteMixin, Base):
    """A named plan: Push/Pull/Legs, Upper/Lower, or the user's own."""

    __tablename__ = "routines"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # "weekday" schedules days against the calendar; "rotation" takes the next
    # day in order whenever the user trains, which is openGym's other mode.
    schedule: Mapped[str] = mapped_column(String(12), default="weekday", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    days: Mapped[list["RoutineDay"]] = relationship(
        back_populates="routine", cascade="all, delete-orphan", order_by="RoutineDay.position"
    )

    __table_args__ = (Index("ix_routines_user_active", "user_id", "is_active"),)


class RoutineDay(TimestampMixin, SoftDeleteMixin, Base):
    """One training day inside a routine."""

    __tablename__ = "routine_days"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    routine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("routines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # 0 = Monday .. 6 = Sunday for a weekday schedule; the running order for a
    # rotation.
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    weekday: Mapped[int | None] = mapped_column(Integer)
    is_rest_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    routine: Mapped[Routine] = relationship(back_populates="days")
    exercises: Mapped[list["RoutineExercise"]] = relationship(
        back_populates="day", cascade="all, delete-orphan", order_by="RoutineExercise.position"
    )

    __table_args__ = (UniqueConstraint("routine_id", "position", name="uq_routine_days_position"),)


class RoutineExercise(TimestampMixin, SoftDeleteMixin, Base):
    """A planned slot: this exercise, this many sets and reps, this much rest."""

    __tablename__ = "routine_exercises"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    routine_day_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("routine_days.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_id: Mapped[str] = mapped_column(
        ForeignKey("exercises.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    target_sets: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    target_reps: Mapped[str | None] = mapped_column(String(24))
    rest_seconds: Mapped[int | None] = mapped_column(Integer)
    superset_group: Mapped[str | None] = mapped_column(String(8))
    notes: Mapped[str | None] = mapped_column(Text)

    day: Mapped[RoutineDay] = relationship(back_populates="exercises")


class WorkoutSession(TimestampMixin, SoftDeleteMixin, Base):
    """One workout the user actually did."""

    __tablename__ = "workout_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    routine_day_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("routine_days.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    feeling: Mapped[int | None] = mapped_column(Integer)
    rpe: Mapped[int | None] = mapped_column(Integer)
    # Set when the session was closed and its totals were computed.
    total_volume_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    sets: Mapped[list["WorkoutSet"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="WorkoutSet.position"
    )

    __table_args__ = (Index("ix_workout_sessions_user_started", "user_id", "started_at"),)


class WorkoutSet(TimestampMixin, SoftDeleteMixin, Base):
    """A single set: the unit that carries weight and reps."""

    __tablename__ = "workout_sets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_id: Mapped[str] = mapped_column(
        ForeignKey("exercises.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # normal | warmup | dropset | rest_pause | failure
    set_type: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    reps: Mapped[int | None] = mapped_column(Integer)
    # Reps in reserve and rate of perceived exertion, openGym's effort column.
    rir: Mapped[int | None] = mapped_column(Integer)
    rpe: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    is_bodyweight: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    added_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped[WorkoutSession] = relationship(back_populates="sets")

    __table_args__ = (Index("ix_workout_sets_session_position", "session_id", "position"),)
