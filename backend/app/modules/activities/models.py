"""Activities, their laps, streams, sets, and the import queue.

The activity shape follows Endurain's: one row per imported or recorded
activity, laps beneath it, streams (the per-sample series) beside it, and the
strength sets an importer found in the file. The set fields are exactly the
ones Endurain's FIT parser reads (``duration``, ``repetitions``, ``weight``,
``set_type``, ``start_time``, plus the raw ``category``/``category_subtype``),
so a file that works there works here.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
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


class Activity(TimestampMixin, SoftDeleteMixin, Base):
    """One activity: imported from a file, or derived from a logged workout."""

    __tablename__ = "activities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str | None] = mapped_column(String(250))
    description: Mapped[str | None] = mapped_column(String(2500))
    private_notes: Mapped[str | None] = mapped_column(Text)

    # running | cycling | swimming | strength_training | walking | other
    activity_type: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    # fit | gpx | tcx | manual
    source: Mapped[str] = mapped_column(String(8), nullable=False)
    # The logged session this activity is the same workout as, when a strength
    # file was imported from the watch that recorded a session already logged in
    # the app. Two records, one workout: this is the link between them, and what
    # stops the totals counting it twice.
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workout_sessions.id", ondelete="SET NULL"), index=True
    )
    # Photos of the activity, as references into the media store (hash + type), so
    # the bytes live in one place and a sweep can see what is still used.
    media: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)

    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str | None] = mapped_column(String(64))
    # Where it started, reverse-geocoded once at import: "Bengaluru, India". Empty
    # when the file carries no positions (a treadmill run) or the geocoder could
    # not answer, and the screen then prints no place rather than a wrong one.
    place: Mapped[str | None] = mapped_column(String(160))

    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    total_elapsed_time_s: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    total_timer_time_s: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    elevation_gain_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    elevation_loss_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    average_speed_mps: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    max_speed_mps: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    average_hr: Mapped[int | None] = mapped_column(Integer)
    max_hr: Mapped[int | None] = mapped_column(Integer)
    average_power: Mapped[int | None] = mapped_column(Integer)
    max_power: Mapped[int | None] = mapped_column(Integer)
    average_cadence: Mapped[int | None] = mapped_column(Integer)
    max_cadence: Mapped[int | None] = mapped_column(Integer)
    calories: Mapped[int | None] = mapped_column(Integer)

    # 0 public, 1 followers, 2 private, Endurain's scale.
    visibility: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    workout_feeling: Mapped[int | None] = mapped_column(Integer)
    workout_rpe: Mapped[int | None] = mapped_column(Integer)

    tracker_manufacturer: Mapped[str | None] = mapped_column(String(120))
    tracker_model: Mapped[str | None] = mapped_column(String(120))
    raw_file_path: Mapped[str | None] = mapped_column(Text)
    # Content hash, so importing the same file twice is a no-op.
    dedup_key: Mapped[str | None] = mapped_column(String(64))

    laps: Mapped[list["ActivityLap"]] = relationship(
        back_populates="activity", cascade="all, delete-orphan", order_by="ActivityLap.index"
    )
    sets: Mapped[list["ActivitySet"]] = relationship(
        back_populates="activity", cascade="all, delete-orphan", order_by="ActivitySet.index"
    )
    streams: Mapped[list["ActivityStream"]] = relationship(
        back_populates="activity", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_activities_user_dedup_key"),
        Index("ix_activities_user_start_time", "user_id", "start_time"),
        Index("ix_activities_user_updated_at", "user_id", "updated_at"),
    )


class ActivityLap(TimestampMixin, Base):
    """A lap or interval inside an activity."""

    __tablename__ = "activity_laps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    elapsed_time_s: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    timer_time_s: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    average_speed_mps: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    average_hr: Mapped[int | None] = mapped_column(Integer)
    max_hr: Mapped[int | None] = mapped_column(Integer)
    average_power: Mapped[int | None] = mapped_column(Integer)
    average_cadence: Mapped[int | None] = mapped_column(Integer)

    activity: Mapped[Activity] = relationship(back_populates="laps")

    __table_args__ = (Index("ix_activity_laps_activity_index", "activity_id", "index"),)


class ActivityStream(TimestampMixin, Base):
    """One series of samples: heart rate, speed, power, position, and so on.

    The values live in a JSON array aligned to the record timestamps, which is
    how Endurain stores streams: a strength session has hundreds of samples, a
    long ride tens of thousands, and one row per series keeps that cheap.
    """

    __tablename__ = "activity_streams"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # time | heart_rate | speed | power | cadence | latlng | altitude | distance
    stream_type: Mapped[str] = mapped_column(String(24), nullable=False)
    values: Mapped[list] = mapped_column(JSON, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    activity: Mapped[Activity] = relationship(back_populates="streams")

    __table_args__ = (
        UniqueConstraint("activity_id", "stream_type", name="uq_activity_streams_type"),
    )


class ActivityExerciseTitle(TimestampMixin, Base):
    """An exercise name carried inside the file, keyed the way FIT keys it."""

    __tablename__ = "activity_exercise_titles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # FIT's exercise category enum and exercise name code, plus the text.
    exercise_category: Mapped[int | None] = mapped_column(Integer)
    exercise_name: Mapped[int | None] = mapped_column(Integer)
    wkt_step_name: Mapped[str] = mapped_column(String(250), nullable=False)
    # The merged catalogue exercise this title resolved to, when it did.
    exercise_id: Mapped[str | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index(
            "ix_activity_exercise_titles_lookup",
            "activity_id",
            "exercise_category",
            "exercise_name",
        ),
    )


class ActivitySet(TimestampMixin, Base):
    """A strength set as the file described it."""

    __tablename__ = "activity_sets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    duration_s: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    repetitions: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    set_type: Mapped[str | None] = mapped_column(String(250))
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    category: Mapped[int | None] = mapped_column(Integer)
    category_subtype: Mapped[int | None] = mapped_column(Integer)

    exercise_title_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("activity_exercise_titles.id", ondelete="SET NULL")
    )
    exercise_id: Mapped[str | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL")
    )
    # The name as the file carried it, kept even when nothing resolved.
    exercise_name: Mapped[str | None] = mapped_column(String(250))

    activity: Mapped[Activity] = relationship(back_populates="sets")

    __table_args__ = (Index("ix_activity_sets_activity_index", "activity_id", "index"),)


class ActivityWorkoutStep(TimestampMixin, Base):
    """A planned step the file described (target reps, rest, intensity)."""

    __tablename__ = "activity_workout_steps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_index: Mapped[int | None] = mapped_column(Integer)
    duration_type: Mapped[str | None] = mapped_column(String(60))
    duration_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    target_type: Mapped[str | None] = mapped_column(String(60))
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    intensity: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    exercise_weight: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    exercise_category: Mapped[int | None] = mapped_column(Integer)
    exercise_name: Mapped[int | None] = mapped_column(Integer)


class GeocodePlace(TimestampMixin, Base):
    """One reverse-geocoded cell: the answer for a rounded start point.

    A row means the cell has been asked about. An empty ``place`` is an answer
    too (open water, unmapped ground), so the next activity from the same cell
    does not ask again. Three decimals is about 110 m: the same park or gym is one
    cell, the next street is not.
    """

    __tablename__ = "geocode_places"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    lat: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    lon: Mapped[Decimal] = mapped_column(Numeric(9, 3), nullable=False)
    place: Mapped[str | None] = mapped_column(String(160))
    source: Mapped[str] = mapped_column(String(24), default="nominatim", nullable=False)

    __table_args__ = (UniqueConstraint("lat", "lon", name="uq_geocode_places_cell"),)


class ImportJob(TimestampMixin, Base):
    """One queued activity import."""

    __tablename__ = "import_jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # queued | running | done | failed
    status: Mapped[str] = mapped_column(String(12), default="queued", nullable=False)
    filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("activities.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSON)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_import_jobs_user_idempotency"),
        Index("ix_import_jobs_user_status", "user_id", "status"),
    )
