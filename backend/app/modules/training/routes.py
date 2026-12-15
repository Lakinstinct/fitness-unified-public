"""Routines, today's session, and logging sets.

Writes that a phone may hold offline carry an ``ETag`` on the read and accept
``If-Match`` on the write, answering ``412`` when the row moved on, so the
client re-reads and merges instead of overwriting.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession, selectinload

from app.core.db import get_db, utcnow
from app.core.deps import CurrentUser
from app.modules.exercises.models import Exercise
from app.modules.training.models import (
    Routine,
    RoutineDay,
    RoutineExercise,
    WorkoutSession,
    WorkoutSet,
)

router = APIRouter(prefix="/training", tags=["training"])


def etag_for(row: Any) -> str:
    """A weak-free ETag built from the row's last change."""

    stamp = row.updated_at.timestamp() if row.updated_at else 0
    return f'"{int(stamp * 1000)}"'


def check_if_match(row: Any, if_match: str | None) -> None:
    """Refuse a stale write."""

    if if_match is None:
        return
    if if_match.strip() != etag_for(row):
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail={"type": "urn:fu:error:stale-write", "title": "stale-write"},
            headers={"ETag": etag_for(row)},
        )


class SetOut(BaseModel):
    id: str
    exercise_id: str
    exercise_name: str | None = None
    position: int
    set_type: str
    weight_kg: float | None
    reps: int | None
    rir: int | None
    rpe: int | None
    duration_seconds: int | None
    is_bodyweight: bool
    added_weight_kg: float | None
    completed_at: str | None
    updated_at: str
    deleted_at: str | None


class SessionOut(BaseModel):
    id: str
    name: str
    routine_day_id: str | None
    started_at: str
    ended_at: str | None
    notes: str | None
    feeling: int | None
    rpe: int | None
    total_volume_kg: float | None
    updated_at: str
    deleted_at: str | None
    sets: list[SetOut] = Field(default_factory=list)


def set_out(row: WorkoutSet, names: dict[str, str]) -> SetOut:
    return SetOut(
        id=str(row.id),
        exercise_id=row.exercise_id,
        exercise_name=names.get(row.exercise_id),
        position=row.position,
        set_type=row.set_type,
        weight_kg=float(row.weight_kg) if row.weight_kg is not None else None,
        reps=row.reps,
        rir=row.rir,
        rpe=row.rpe,
        duration_seconds=row.duration_seconds,
        is_bodyweight=row.is_bodyweight,
        added_weight_kg=float(row.added_weight_kg) if row.added_weight_kg is not None else None,
        completed_at=row.completed_at.isoformat() if row.completed_at else None,
        updated_at=row.updated_at.isoformat(),
        deleted_at=row.deleted_at.isoformat() if row.deleted_at else None,
    )


def session_out(row: WorkoutSession, names: dict[str, str]) -> SessionOut:
    return SessionOut(
        id=str(row.id),
        name=row.name,
        routine_day_id=str(row.routine_day_id) if row.routine_day_id else None,
        started_at=row.started_at.isoformat(),
        ended_at=row.ended_at.isoformat() if row.ended_at else None,
        notes=row.notes,
        feeling=row.feeling,
        rpe=row.rpe,
        total_volume_kg=float(row.total_volume_kg) if row.total_volume_kg is not None else None,
        updated_at=row.updated_at.isoformat(),
        deleted_at=row.deleted_at.isoformat() if row.deleted_at else None,
        sets=[set_out(item, names) for item in row.sets if item.deleted_at is None],
    )


def exercise_names(db: DbSession, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = db.scalars(select(Exercise).where(Exercise.id.in_(ids))).all()
    return {row.id: row.name for row in rows}


class RoutineExerciseIn(BaseModel):
    exercise_id: str
    target_sets: int = Field(default=3, ge=0, le=20)
    target_reps: str | None = None
    rest_seconds: int | None = Field(default=None, ge=0, le=900)
    superset_group: str | None = None
    notes: str | None = None


class RoutineDayIn(BaseModel):
    name: str
    weekday: int | None = Field(default=None, ge=0, le=6)
    is_rest_day: bool = False
    exercises: list[RoutineExerciseIn] = Field(default_factory=list)


class RoutineIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    schedule: str = Field(default="weekday", pattern="^(weekday|rotation)$")
    notes: str | None = None
    days: list[RoutineDayIn] = Field(default_factory=list)


class RoutineExerciseOut(BaseModel):
    id: str
    exercise_id: str
    exercise_name: str | None
    position: int
    target_sets: int
    target_reps: str | None
    rest_seconds: int | None
    superset_group: str | None


class RoutineDayOut(BaseModel):
    id: str
    name: str
    position: int
    weekday: int | None
    is_rest_day: bool
    exercises: list[RoutineExerciseOut]


class RoutineOut(BaseModel):
    id: str
    name: str
    schedule: str
    is_active: bool
    notes: str | None
    updated_at: str
    days: list[RoutineDayOut]


def routine_out(row: Routine, names: dict[str, str]) -> RoutineOut:
    return RoutineOut(
        id=str(row.id),
        name=row.name,
        schedule=row.schedule,
        is_active=row.is_active,
        notes=row.notes,
        updated_at=row.updated_at.isoformat(),
        days=[
            RoutineDayOut(
                id=str(day.id),
                name=day.name,
                position=day.position,
                weekday=day.weekday,
                is_rest_day=day.is_rest_day,
                exercises=[
                    RoutineExerciseOut(
                        id=str(item.id),
                        exercise_id=item.exercise_id,
                        exercise_name=names.get(item.exercise_id),
                        position=item.position,
                        target_sets=item.target_sets,
                        target_reps=item.target_reps,
                        rest_seconds=item.rest_seconds,
                        superset_group=item.superset_group,
                    )
                    for item in day.exercises
                    if item.deleted_at is None
                ],
            )
            for day in row.days
            if day.deleted_at is None
        ],
    )


@router.post("/routines", status_code=status.HTTP_201_CREATED, response_model=RoutineOut)
def create_routine(
    payload: RoutineIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> RoutineOut:
    """Create a routine with its days and planned exercises."""

    known = {
        row_id
        for row_id in db.scalars(
            select(Exercise.id).where(Exercise.id.in_([e.exercise_id for d in payload.days for e in d.exercises] or [""]))
        )
    }
    for day in payload.days:
        for item in day.exercises:
            if item.exercise_id not in known:
                raise HTTPException(
                    status_code=422,
                    detail={"type": "urn:fu:error:unknown-exercise", "title": item.exercise_id},
                )

    routine = Routine(user_id=user.id, name=payload.name, schedule=payload.schedule, notes=payload.notes)
    for index, day_in in enumerate(payload.days):
        day = RoutineDay(
            name=day_in.name,
            position=index,
            weekday=day_in.weekday,
            is_rest_day=day_in.is_rest_day,
        )
        for position, item in enumerate(day_in.exercises):
            day.exercises.append(
                RoutineExercise(
                    exercise_id=item.exercise_id,
                    position=position,
                    target_sets=item.target_sets,
                    target_reps=item.target_reps,
                    rest_seconds=item.rest_seconds,
                    superset_group=item.superset_group,
                    notes=item.notes,
                )
            )
        routine.days.append(day)
    db.add(routine)
    db.commit()
    db.refresh(routine)
    names = exercise_names(
        db, {item.exercise_id for day in routine.days for item in day.exercises}
    )
    return routine_out(routine, names)


@router.get("/routines", response_model=list[RoutineOut])
def list_routines(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> list[RoutineOut]:
    """The caller's routines."""

    rows = db.scalars(
        select(Routine)
        .where(Routine.user_id == user.id, Routine.deleted_at.is_(None))
        .options(selectinload(Routine.days).selectinload(RoutineDay.exercises))
        .order_by(Routine.created_at)
    ).all()
    names = exercise_names(
        db, {item.exercise_id for row in rows for day in row.days for item in day.exercises}
    )
    return [routine_out(row, names) for row in rows]


def _active_routine(db: DbSession, user_id: uuid.UUID) -> Routine | None:
    return db.scalar(
        select(Routine)
        .where(Routine.user_id == user_id, Routine.is_active.is_(True), Routine.deleted_at.is_(None))
        .options(selectinload(Routine.days).selectinload(RoutineDay.exercises))
        .order_by(Routine.created_at.desc())
    )


@router.get("/today", response_model=dict)
def today(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> dict:
    """Resolve today's training day from the active routine.

    A weekday routine picks the day whose ``weekday`` matches today (with the
    account's week start honoured only for display); a rotation routine picks
    the day after the last one trained.
    """

    routine = _active_routine(db, user.id)
    if routine is None:
        return {"routine": None, "day": None, "reason": "no-active-routine"}

    days = [day for day in routine.days if day.deleted_at is None]
    if not days:
        return {"routine": routine_out(routine, {}), "day": None, "reason": "empty-routine"}

    chosen: RoutineDay | None = None
    if routine.schedule == "rotation":
        last = db.scalar(
            select(WorkoutSession)
            .where(
                WorkoutSession.user_id == user.id,
                WorkoutSession.routine_day_id.is_not(None),
                WorkoutSession.deleted_at.is_(None),
            )
            .order_by(WorkoutSession.started_at.desc())
            .limit(1)
        )
        ordered = sorted(days, key=lambda d: d.position)
        if last is None:
            chosen = ordered[0]
        else:
            positions = [d.position for d in ordered]
            try:
                last_index = positions.index(
                    next(d.position for d in ordered if d.id == last.routine_day_id)
                )
            except (StopIteration, ValueError):
                last_index = -1
            chosen = ordered[(last_index + 1) % len(ordered)]
    else:
        weekday = datetime.now().astimezone().weekday()
        chosen = next((day for day in days if day.weekday == weekday), None)

    names = exercise_names(db, {item.exercise_id for day in days for item in day.exercises})
    view = routine_out(routine, names)
    day_view = next((day for day in view.days if day.id == str(chosen.id)), None) if chosen else None
    return {
        "routine": view,
        "day": day_view,
        "reason": None if day_view else "rest-day",
    }


class SessionIn(BaseModel):
    name: str | None = None
    routine_day_id: uuid.UUID | None = None
    started_at: datetime | None = None
    notes: str | None = None


@router.post("/sessions", status_code=status.HTTP_201_CREATED, response_model=SessionOut)
def start_session(
    payload: SessionIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> SessionOut:
    """Start a workout."""

    name = payload.name
    if name is None and payload.routine_day_id is not None:
        day = db.get(RoutineDay, payload.routine_day_id)
        if day is not None:
            name = day.name
    row = WorkoutSession(
        user_id=user.id,
        routine_day_id=payload.routine_day_id,
        name=name or "Workout",
        started_at=payload.started_at or utcnow(),
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return session_out(row, {})


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[SessionOut]:
    """Recent workouts."""

    rows = db.scalars(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user.id, WorkoutSession.deleted_at.is_(None))
        .options(selectinload(WorkoutSession.sets))
        .order_by(WorkoutSession.started_at.desc())
        .limit(limit)
    ).all()
    names = exercise_names(db, {item.exercise_id for row in rows for item in row.sets})
    return [session_out(row, names) for row in rows]


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(
    session_id: uuid.UUID,
    user: CurrentUser,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> SessionOut:
    """One workout with its sets, carrying an ETag."""

    row = db.get(WorkoutSession, session_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    response.headers["ETag"] = etag_for(row)
    return session_out(row, exercise_names(db, {item.exercise_id for item in row.sets}))


class SessionPatch(BaseModel):
    name: str | None = None
    notes: str | None = None
    feeling: int | None = Field(default=None, ge=0, le=100)
    rpe: int | None = Field(default=None, ge=0, le=100)
    ended_at: datetime | None = None


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def patch_session(
    session_id: uuid.UUID,
    payload: SessionPatch,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> SessionOut:
    """Update a workout, refusing a stale write."""

    row = db.get(WorkoutSession, session_id)
    if row is None or row.user_id != user.id or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    check_if_match(row, if_match)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)

    if payload.ended_at is not None:
        volume = sum(
            (item.weight_kg or 0) * (item.reps or 0)
            for item in row.sets
            if item.deleted_at is None and not item.is_bodyweight
        )
        row.total_volume_kg = Decimal(volume)
    db.add(row)
    db.commit()
    db.refresh(row)
    return session_out(row, exercise_names(db, {item.exercise_id for item in row.sets}))


class SetIn(BaseModel):
    exercise_id: str
    position: int | None = None
    set_type: str = Field(default="normal", pattern="^(normal|warmup|dropset|rest_pause|failure)$")
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    rir: int | None = Field(default=None, ge=0, le=10)
    rpe: int | None = Field(default=None, ge=0, le=100)
    duration_seconds: int | None = Field(default=None, ge=0, le=36000)
    is_bodyweight: bool = False
    added_weight_kg: float | None = Field(default=None, ge=0, le=500)
    completed_at: datetime | None = None


@router.post(
    "/sessions/{session_id}/sets", status_code=status.HTTP_201_CREATED, response_model=SetOut
)
def add_set(
    session_id: uuid.UUID,
    payload: SetIn,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
) -> SetOut:
    """Log one set."""

    session = db.get(WorkoutSession, session_id)
    if session is None or session.user_id != user.id or session.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    if db.get(Exercise, payload.exercise_id) is None:
        raise HTTPException(status_code=422, detail={"type": "urn:fu:error:unknown-exercise"})

    position = payload.position
    if position is None:
        position = (
            db.scalar(
                select(func.max(WorkoutSet.position)).where(WorkoutSet.session_id == session_id)
            )
            or 0
        ) + 1

    row = WorkoutSet(
        session_id=session_id,
        exercise_id=payload.exercise_id,
        position=position,
        set_type=payload.set_type,
        weight_kg=Decimal(str(payload.weight_kg)) if payload.weight_kg is not None else None,
        reps=payload.reps,
        rir=payload.rir,
        rpe=payload.rpe,
        duration_seconds=payload.duration_seconds,
        is_bodyweight=payload.is_bodyweight,
        added_weight_kg=(
            Decimal(str(payload.added_weight_kg)) if payload.added_weight_kg is not None else None
        ),
        completed_at=payload.completed_at or utcnow(),
    )
    db.add(row)
    # Touch the session so its ETag moves when a set lands.
    session.updated_at = utcnow()
    db.add(session)
    db.commit()
    db.refresh(row)
    return set_out(row, exercise_names(db, {row.exercise_id}))


class SetPatch(BaseModel):
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    rir: int | None = Field(default=None, ge=0, le=10)
    rpe: int | None = Field(default=None, ge=0, le=100)
    duration_seconds: int | None = Field(default=None, ge=0, le=36000)
    set_type: str | None = None
    completed_at: datetime | None = None


@router.patch("/sets/{set_id}", response_model=SetOut)
def patch_set(
    set_id: uuid.UUID,
    payload: SetPatch,
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> SetOut:
    """Correct a set."""

    row = db.get(WorkoutSet, set_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    session = db.get(WorkoutSession, row.session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    check_if_match(row, if_match)

    data = payload.model_dump(exclude_unset=True)
    for field in ("weight_kg",):
        if field in data and data[field] is not None:
            data[field] = Decimal(str(data[field]))
    for field, value in data.items():
        setattr(row, field, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return set_out(row, exercise_names(db, {row.exercise_id}))


@router.delete("/sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_set(
    set_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    """Remove a set. The row is kept so a phone can sync the deletion."""

    row = db.get(WorkoutSet, set_id)
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    session = db.get(WorkoutSession, row.session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    row.deleted_at = utcnow()
    db.add(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
