"""Turn an uploaded file into an activity, its laps, streams and sets."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import timezone
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.db import get_session_factory, utcnow
from app.modules.activities.models import (
    Activity,
    ActivityExerciseTitle,
    ActivityLap,
    ActivitySet,
    ActivityStream,
    ActivityWorkoutStep,
    ImportJob,
)
from app.modules.activities.parsers import registry
from app.modules.activities.parsers.base import ParseError, ParsedActivity
from app.modules.activities.geocode import attach_place
from app.modules.exercises.models import Exercise

logger = logging.getLogger(__name__)


def _resolve_exercise(db: DbSession, name: str | None) -> str | None:
    """Find the catalogue exercise a file's exercise name refers to.

    A name that matches nothing in the catalogue is kept as text on the set
    rather than dropped, so the activity still shows what was lifted.
    """

    if not name:
        return None
    cleaned = name.strip()
    if not cleaned:
        return None
    row = db.scalar(select(Exercise).where(func.lower(Exercise.name) == cleaned.lower()))
    return row.id if row is not None else None


def persist(db: DbSession, user_id: uuid.UUID, parsed: ParsedActivity, dedup_key: str) -> Activity:
    """Write a parsed file into the database."""

    # (user_id, dedup_key) is unique across every row, deleted ones included. A deleted activity
    # keeps its row, so hand the key back before writing the re-import.
    db.execute(
        update(Activity)
        .where(
            Activity.user_id == user_id,
            Activity.dedup_key == dedup_key,
            Activity.deleted_at.is_not(None),
        )
        .values(dedup_key=None)
    )

    activity = Activity(
        user_id=user_id,
        name=parsed.name,
        activity_type=parsed.activity_type,
        source=parsed.source,
        start_time=parsed.start_time,
        end_time=parsed.end_time,
        timezone=parsed.timezone,
        distance_m=parsed.distance_m,
        total_elapsed_time_s=parsed.total_elapsed_time_s,
        total_timer_time_s=parsed.total_timer_time_s,
        elevation_gain_m=parsed.elevation_gain_m,
        elevation_loss_m=parsed.elevation_loss_m,
        average_speed_mps=parsed.average_speed_mps,
        max_speed_mps=parsed.max_speed_mps,
        average_hr=parsed.average_hr,
        max_hr=parsed.max_hr,
        average_power=parsed.average_power,
        max_power=parsed.max_power,
        average_cadence=parsed.average_cadence,
        max_cadence=parsed.max_cadence,
        calories=parsed.calories,
        tracker_manufacturer=parsed.tracker_manufacturer,
        tracker_model=parsed.tracker_model,
        dedup_key=dedup_key,
    )
    db.add(activity)
    db.flush()

    for lap in parsed.laps:
        db.add(
            ActivityLap(
                activity_id=activity.id,
                index=lap.index,
                start_time=lap.start_time,
                elapsed_time_s=lap.elapsed_time_s,
                timer_time_s=lap.timer_time_s,
                distance_m=lap.distance_m,
                average_speed_mps=lap.average_speed_mps,
                average_hr=lap.average_hr,
                max_hr=lap.max_hr,
                average_power=lap.average_power,
                average_cadence=lap.average_cadence,
            )
        )

    for stream_type, values in parsed.streams.items():
        if not values:
            continue
        db.add(
            ActivityStream(
                activity_id=activity.id,
                stream_type=stream_type,
                values=values,
                sample_count=len(values),
            )
        )

    titles: dict[tuple[int | None, int | None], ActivityExerciseTitle] = {}
    for title in parsed.titles:
        row = ActivityExerciseTitle(
            activity_id=activity.id,
            exercise_category=title.exercise_category,
            exercise_name=title.exercise_name,
            wkt_step_name=title.wkt_step_name,
            exercise_id=_resolve_exercise(db, title.wkt_step_name),
        )
        titles[(title.exercise_category, title.exercise_name)] = row
        db.add(row)
    db.flush()

    for item in parsed.sets:
        title = titles.get((item.category, item.category_subtype))
        if title is None and len(titles) == 1:
            # A file that carries one title and unnamed sets: the sets belong
            # to it.
            title = next(iter(titles.values()))
        exercise_name = title.wkt_step_name if title is not None else None
        db.add(
            ActivitySet(
                activity_id=activity.id,
                index=item.index,
                duration_s=item.duration_s,
                repetitions=item.repetitions,
                weight_kg=item.weight_kg,
                set_type=item.set_type,
                start_time=item.start_time,
                category=item.category,
                category_subtype=item.category_subtype,
                exercise_title_id=title.id if title is not None else None,
                exercise_id=title.exercise_id if title is not None else None,
                exercise_name=exercise_name,
            )
        )

    for step in parsed.steps:
        db.add(
            ActivityWorkoutStep(
                activity_id=activity.id,
                message_index=step.message_index,
                duration_type=step.duration_type,
                duration_value=step.duration_value,
                target_type=step.target_type,
                target_value=step.target_value,
                intensity=step.intensity,
                notes=step.notes,
                exercise_weight=step.exercise_weight,
                exercise_category=step.exercise_category,
                exercise_name=step.exercise_name,
            )
        )

    db.commit()
    db.refresh(activity)

    # The place is a nicety, not part of the file: an import that worked must never
    # fail because a geocoder was slow, throttled or down (docs/PARITY-PLAN.md,
    # stage 3). One lookup per new rounded start point, cached from then on.
    try:
        attach_place(db, activity, parsed)
    except Exception:  # the import is what matters here, not the lookup
        logger.warning("place lookup failed for activity %s", activity.id, exc_info=True)

    return activity


def process_job(job_id: uuid.UUID) -> None:
    """Run one queued import. Safe to call from a background task."""

    session = get_session_factory()()
    try:
        job = session.get(ImportJob, job_id)
        if job is None or job.status in ("done", "failed"):
            return

        job.status = "running"
        session.add(job)
        session.commit()

        try:
            path = Path(job.detail["path"]) if job.detail else None
            if path is None or not path.is_file():
                raise ParseError("the uploaded file is no longer on disk")
            data = path.read_bytes()

            # Same rule as the route's duplicate check: a deleted activity is gone for dedupe
            # purposes, so a file imported again after a delete is parsed and stored afresh.
            existing = session.scalar(
                select(Activity).where(
                    Activity.user_id == job.user_id,
                    Activity.dedup_key == job.detail.get("dedup_key"),
                    Activity.deleted_at.is_(None),
                )
            )
            if existing is not None:
                job.status = "done"
                job.activity_id = existing.id
                job.detail = {**(job.detail or {}), "deduplicated": True}
                session.add(job)
                session.commit()
                return

            data = registry.decompress(data, job.filename)
            kind = job.detail.get("format") or registry.detect(job.filename, job.content_type, data)
            parsed = registry.parse(kind, data)
            if not parsed.name:
                stem = (job.filename or "").rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
                if parsed.activity_type == "strength_training":
                    parsed.name = "Strength training"
                elif stem:
                    parsed.name = stem[:1].upper() + stem[1:]
                else:
                    parsed.name = "Activity"
            if parsed.start_time is None:
                parsed.start_time = utcnow().astimezone(timezone.utc)

            activity = persist(session, job.user_id, parsed, job.detail.get("dedup_key"))
            activity.raw_file_path = str(path)
            session.add(activity)

            job.status = "done"
            job.activity_id = activity.id
            job.detail = {
                **(job.detail or {}),
                "format": kind,
                "laps": len(parsed.laps),
                "sets": len(parsed.sets),
                "streams": sorted(parsed.streams),
            }
            session.add(job)
            session.commit()
        except ParseError as exc:
            job.status = "failed"
            job.error = str(exc)
            session.add(job)
            session.commit()
        except Exception as exc:  # a bug must not leave the job running forever
            logger.exception("import failed")
            job.status = "failed"
            job.error = f"{type(exc).__name__}: {exc}"
            session.add(job)
            session.commit()
    finally:
        session.close()


def content_key(data: bytes) -> str:
    """The stable identity of an uploaded file."""

    return hashlib.sha256(data).hexdigest()


def import_dir(user_id: uuid.UUID) -> Path:
    """Where one user's uploaded files live."""

    directory = Path(get_settings().data_dir) / "imports" / str(user_id)
    directory.mkdir(parents=True, exist_ok=True)
    return directory
