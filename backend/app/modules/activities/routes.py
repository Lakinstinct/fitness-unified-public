"""Activities: upload, import status, list, detail, edit.

The upload contract is Endurain's: a multipart ``file`` field, an
``Idempotency-Key`` that must be an RFC 9651 quoted string, an answer of
``202`` with ``content-location`` and ``retry-after``, and a job to poll.
"""

from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession, selectinload

from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.deps import CurrentUser
from app.modules.activities.importer import content_key, import_dir, process_job
from app.modules.activities.models import Activity, ActivitySet, ImportJob
from app.modules.activities.parsers import registry
from app.modules.training.models import WorkoutSession
from app.modules.activities.parsers.base import ParseError
from app.modules.training.routes import check_if_match, etag_for

router = APIRouter(prefix="/activities", tags=["activities"])

# RFC 9651 quoted string: "..." with optional escaped characters inside.
_QUOTED = re.compile(r'^"(?:[^"\\]|\\.)*"$')


def parse_idempotency_key(value: str | None) -> str | None:
    """Validate the header and return its unquoted value."""

    if value is None:
        return None
    if not _QUOTED.match(value.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"type": "urn:fu:error:invalid-idempotency-key", "title": "invalid-idempotency-key"},
        )
    return value.strip()[1:-1]


class ImportAccepted(BaseModel):
    job_id: str
    status: str
    content_location: str


@router.post("/import", status_code=status.HTTP_202_ACCEPTED, response_model=ImportAccepted)
async def import_activity(
    background: BackgroundTasks,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    response: Response,
    file: Annotated[UploadFile, File()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ImportAccepted:
    """Queue one activity file for import."""

    key = parse_idempotency_key(idempotency_key)

    if key is not None:
        existing = db.scalar(
            select(ImportJob).where(ImportJob.user_id == user.id, ImportJob.idempotency_key == key)
        )
        if existing is not None:
            location = f"{get_settings().root_path}/activities/import/{existing.id}"
            response.headers["content-location"] = location
            response.headers["retry-after"] = "2"
            return ImportAccepted(job_id=str(existing.id), status=existing.status, content_location=location)

    settings = get_settings()
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail={"type": "urn:fu:error:empty-file"})
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail={"type": "urn:fu:error:file-too-large"})

    try:
        data = registry.decompress(data, file.filename)
        kind = registry.detect(file.filename, file.content_type, data)
    except ParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"type": "urn:fu:error:unsupported-format", "title": str(exc)},
        ) from exc

    dedup_key = content_key(data)
    # A deleted activity keeps its row (soft delete) so it must not answer here: the same file
    # imported again after a delete has to come back, not point at an activity that is gone.
    duplicate = db.scalar(
        select(Activity).where(
            Activity.user_id == user.id,
            Activity.dedup_key == dedup_key,
            Activity.deleted_at.is_(None),
        )
    )
    if duplicate is not None:
        job = ImportJob(
            user_id=user.id,
            status="done",
            filename=file.filename,
            content_type=file.content_type,
            idempotency_key=key,
            activity_id=duplicate.id,
            detail={"dedup_key": dedup_key, "format": kind, "deduplicated": True},
        )
        db.add(job)
        db.commit()
        location = f"{settings.root_path}/activities/import/{job.id}"
        response.headers["content-location"] = location
        response.headers["retry-after"] = "1"
        return ImportAccepted(job_id=str(job.id), status="done", content_location=location)

    directory = import_dir(user.id)
    path = directory / f"{uuid.uuid4()}.{kind}"
    path.write_bytes(data)

    job = ImportJob(
        user_id=user.id,
        status="queued",
        filename=file.filename,
        content_type=file.content_type,
        idempotency_key=key,
        detail={"path": str(path), "dedup_key": dedup_key, "format": kind, "size": len(data)},
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background.add_task(process_job, job.id)

    location = f"{settings.root_path}/activities/import/{job.id}"
    response.headers["content-location"] = location
    response.headers["retry-after"] = "2"
    return ImportAccepted(job_id=str(job.id), status=job.status, content_location=location)


class JobOut(BaseModel):
    job_id: str
    status: str
    filename: str | None
    activity_id: str | None
    error: str | None
    detail: dict | None


@router.get("/import/{job_id}", response_model=JobOut)
def import_status(
    job_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> JobOut:
    """Read an import job."""

    job = db.get(ImportJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    return JobOut(
        job_id=str(job.id),
        status=job.status,
        filename=job.filename,
        activity_id=str(job.activity_id) if job.activity_id else None,
        error=job.error,
        detail=job.detail,
    )


class SetDetail(BaseModel):
    id: str
    index: int
    exercise_name: str | None
    exercise_id: str | None
    set_type: str | None
    repetitions: int | None
    weight_kg: float | None
    duration_s: float | None
    start_time: str | None


class LapDetail(BaseModel):
    index: int
    start_time: str | None
    elapsed_time_s: float | None
    distance_m: float | None
    average_hr: int | None
    max_hr: int | None
    average_speed_mps: float | None


class LinkSessionIn(BaseModel):
    session_id: uuid.UUID | None = None


class ActivitySummary(BaseModel):
    id: str
    name: str | None
    activity_type: str
    source: str
    start_time: str
    end_time: str | None
    # "Bengaluru, India": reverse-geocoded once at import. Empty when the file has
    # no positions or the geocoder could not answer, and the header then prints
    # nothing rather than a wrong place.
    place: str | None = None
    distance_m: float | None
    total_elapsed_time_s: float | None
    average_hr: int | None
    max_hr: int | None
    visibility: int
    # The logged session this activity is the same workout as, when it has been
    # linked: two records, one workout (docs/ARCHITECTURE.md, "One workout, two
    # records").
    session_id: str | None = None
    media: list[dict] = []
    updated_at: str
    deleted_at: str | None


class ActivityDetail(ActivitySummary):
    description: str | None
    private_notes: str | None
    total_timer_time_s: float | None
    elevation_gain_m: float | None
    elevation_loss_m: float | None
    average_speed_mps: float | None
    max_speed_mps: float | None
    average_power: int | None
    max_power: int | None
    average_cadence: int | None
    calories: int | None
    tracker_manufacturer: str | None
    tracker_model: str | None
    laps: list[LapDetail]
    sets: list[SetDetail]
    streams: dict[str, int]
    # The gear this activity was done with, if any: the activity screen shows it and offers the
    # ones it does not have (docs/PARITY-PLAN.md, stage 1).
    gear: list[dict] = []


def _summary(row: Activity) -> ActivitySummary:
    return ActivitySummary(
        id=str(row.id),
        name=row.name,
        activity_type=row.activity_type,
        source=row.source,
        start_time=row.start_time.isoformat(),
        end_time=row.end_time.isoformat() if row.end_time else None,
        place=row.place,
        distance_m=float(row.distance_m) if row.distance_m is not None else None,
        total_elapsed_time_s=(
            float(row.total_elapsed_time_s) if row.total_elapsed_time_s is not None else None
        ),
        average_hr=row.average_hr,
        max_hr=row.max_hr,
        visibility=row.visibility,
        session_id=str(row.session_id) if row.session_id else None,
        media=list(row.media or []),
        updated_at=row.updated_at.isoformat(),
        deleted_at=row.deleted_at.isoformat() if row.deleted_at else None,
    )


def _gear_of(db: DbSession, activity_id) -> list[dict]:
    """The gear attributed to one activity, as id and name."""

    from app.modules.gear.models import ActivityGear, Gear

    rows = db.execute(
        select(Gear.id, Gear.name).join(ActivityGear, ActivityGear.gear_id == Gear.id).where(
            ActivityGear.activity_id == activity_id
        )
    ).all()
    return [{"id": str(gid), "name": name} for gid, name in rows]


def _detail(row: Activity) -> ActivityDetail:
    return ActivityDetail(
        **_summary(row).model_dump(),
        description=row.description,
        private_notes=row.private_notes,
        total_timer_time_s=(
            float(row.total_timer_time_s) if row.total_timer_time_s is not None else None
        ),
        elevation_gain_m=float(row.elevation_gain_m) if row.elevation_gain_m is not None else None,
        elevation_loss_m=float(row.elevation_loss_m) if row.elevation_loss_m is not None else None,
        average_speed_mps=(
            float(row.average_speed_mps) if row.average_speed_mps is not None else None
        ),
        max_speed_mps=float(row.max_speed_mps) if row.max_speed_mps is not None else None,
        average_power=row.average_power,
        max_power=row.max_power,
        average_cadence=row.average_cadence,
        calories=row.calories,
        tracker_manufacturer=row.tracker_manufacturer,
        tracker_model=row.tracker_model,
        laps=[
            LapDetail(
                index=lap.index,
                start_time=lap.start_time.isoformat() if lap.start_time else None,
                elapsed_time_s=float(lap.elapsed_time_s) if lap.elapsed_time_s is not None else None,
                distance_m=float(lap.distance_m) if lap.distance_m is not None else None,
                average_hr=lap.average_hr,
                max_hr=lap.max_hr,
                average_speed_mps=(
                    float(lap.average_speed_mps) if lap.average_speed_mps is not None else None
                ),
            )
            for lap in row.laps
        ],
        sets=[
            SetDetail(
                id=str(item.id),
                index=item.index,
                exercise_name=item.exercise_name,
                exercise_id=item.exercise_id,
                set_type=item.set_type,
                repetitions=item.repetitions,
                weight_kg=float(item.weight_kg) if item.weight_kg is not None else None,
                duration_s=float(item.duration_s) if item.duration_s is not None else None,
                start_time=item.start_time.isoformat() if item.start_time else None,
            )
            for item in row.sets
        ],
        streams={stream.stream_type: stream.sample_count for stream in row.streams},
    )


@router.get("", response_model=dict)
def list_activities(
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    activity_type: Annotated[str | None, Query()] = None,
) -> dict:
    """The caller's activities, newest first."""

    stmt = select(Activity).where(Activity.user_id == user.id, Activity.deleted_at.is_(None))
    if activity_type:
        stmt = stmt.where(Activity.activity_type == activity_type)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Activity.start_time.desc()).limit(limit).offset(offset)).all()
    return {
        "count": total,
        "limit": limit,
        "offset": offset,
        "items": [_summary(row) for row in rows],
    }


@router.get("/{activity_id}", response_model=ActivityDetail)
def get_activity(
    activity_id: uuid.UUID,
    user: CurrentUser,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> ActivityDetail:
    """One activity with its laps, sets and a list of its streams."""

    row = db.scalar(
        select(Activity)
        .where(Activity.id == activity_id, Activity.user_id == user.id)
        .options(
            selectinload(Activity.laps),
            selectinload(Activity.sets),
            selectinload(Activity.streams),
        )
    )
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    response.headers["ETag"] = etag_for(row)
    detail = _detail(row)
    detail.gear = _gear_of(db, row.id)
    return detail


@router.get("/{activity_id}/splits", response_model=dict)
def get_splits(
    activity_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    unit: str = "km",
) -> dict:
    """The per-unit table: distance, time, pace, climb and heart rate for each whole kilometre.

    Computed here once so the screen, the API and anything else that asks agree, and so a phone
    does not have to walk tens of thousands of samples to draw a table.
    """

    from app.modules.activities import splits as splits_module
    from app.modules.activities.models import ActivityStream

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})

    streams = {
        stream.stream_type: stream.values
        for stream in db.scalars(
            select(ActivityStream).where(ActivityStream.activity_id == row.id)
        )
    }
    rows = splits_module.splits(
        distance=streams.get("distance"),
        time=streams.get("time"),
        altitude=streams.get("altitude"),
        heart_rate=streams.get("heart_rate"),
        unit="mi" if unit == "mi" else "km",
    )
    return splits_module.to_payload(rows, unit="mi" if unit == "mi" else "km")


@router.get("/{activity_id}/streams/{stream_type}", response_model=dict)
def get_stream(
    activity_id: uuid.UUID,
    stream_type: str,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict:
    """One series of samples, for a chart or a map."""

    from app.modules.activities.models import ActivityStream

    row = db.scalar(
        select(ActivityStream)
        .join(Activity, ActivityStream.activity_id == Activity.id)
        .where(
            ActivityStream.activity_id == activity_id,
            ActivityStream.stream_type == stream_type,
            Activity.user_id == user.id,
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    return {"stream_type": row.stream_type, "sample_count": row.sample_count, "values": row.values}


class ActivityPatch(BaseModel):
    name: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, max_length=2500)
    private_notes: str | None = None
    visibility: int | None = Field(default=None, ge=0, le=2)
    workout_feeling: int | None = Field(default=None, ge=0, le=100)
    workout_rpe: int | None = Field(default=None, ge=0, le=100)


@router.patch("/{activity_id}", response_model=ActivityDetail)
def patch_activity(
    activity_id: uuid.UUID,
    payload: ActivityPatch,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> ActivityDetail:
    """Rename or re-scope an activity."""

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    check_if_match(row, if_match)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    detail = _detail(row)
    detail.gear = _gear_of(db, row.id)
    return detail


class MediaIn(BaseModel):
    hash: str = Field(pattern="^[0-9a-f]{64}$")
    mime: str = Field(max_length=40)


@router.post("/{activity_id}/media")
def add_media(
    activity_id: uuid.UUID,
    payload: MediaIn,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict:
    """Attach a photo already in the media store to this activity."""

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    if not payload.mime.startswith("image/"):
        raise HTTPException(status_code=415, detail={"type": "urn:fu:error:not-an-image"})

    from app.modules.opengym_compat.media import _find

    if _find(user.id, payload.hash) is None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:media-missing"})

    media = [item for item in (row.media or []) if item.get("hash") != payload.hash]
    if len(media) >= 20:
        raise HTTPException(status_code=409, detail={"type": "urn:fu:error:too-many-photos"})
    media.append({"hash": payload.hash, "mime": payload.mime})
    row.media = media
    db.add(row)
    db.commit()
    return {"media": media}


@router.delete("/{activity_id}/media/{digest}", status_code=status.HTTP_204_NO_CONTENT)
def remove_media(
    activity_id: uuid.UUID,
    digest: str,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> Response:
    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    row.media = [item for item in (row.media or []) if item.get("hash") != digest]
    db.add(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{activity_id}/session-candidates")
def session_candidates(
    activity_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> dict:
    """Logged sessions that could be the same workout as this activity.

    Same profile, starting within two hours of the activity, not already linked to
    another activity. That is the honest window: a watch file and a logged session
    of one workout never start further apart than that, and guessing wider would
    offer the wrong session on a two-a-day.
    """

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    window = timedelta(hours=2)
    linked = select(Activity.session_id).where(
        Activity.user_id == user.id, Activity.session_id.is_not(None), Activity.id != row.id
    )
    candidates = db.scalars(
        select(WorkoutSession)
        .where(
            WorkoutSession.user_id == user.id,
            WorkoutSession.deleted_at.is_(None),
            WorkoutSession.started_at >= row.start_time - window,
            WorkoutSession.started_at <= row.start_time + window,
            WorkoutSession.id.not_in(linked),
        )
        .order_by(WorkoutSession.started_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": str(session.id),
                "name": session.name,
                "started_at": session.started_at.isoformat(),
                "ended_at": session.ended_at.isoformat() if session.ended_at else None,
                "total_volume_kg": float(session.total_volume_kg) if session.total_volume_kg is not None else None,
            }
            for session in candidates
        ]
    }


@router.post("/{activity_id}/link-session")
def link_session(
    activity_id: uuid.UUID,
    payload: LinkSessionIn,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict:
    """Say that this activity and a logged session are the same workout."""

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    if payload.session_id is None:
        row.session_id = None
        db.add(row)
        db.commit()
        return {"ok": True, "session_id": None}
    session = db.get(WorkoutSession, payload.session_id)
    if session is None or session.user_id != user.id or session.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:session-not-found"})
    taken = db.scalar(
        select(Activity).where(
            Activity.user_id == user.id,
            Activity.session_id == session.id,
            Activity.id != row.id,
            Activity.deleted_at.is_(None),
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail={"type": "urn:fu:error:session-already-linked"})
    row.session_id = session.id
    db.add(row)
    db.commit()
    return {"ok": True, "session_id": str(session.id)}


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(
    activity_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    """Remove an activity. The row stays so a phone can sync the deletion."""

    row = db.get(Activity, activity_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    row.deleted_at = utcnow()
    db.add(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
