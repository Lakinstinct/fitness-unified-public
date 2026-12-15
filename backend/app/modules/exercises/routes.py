"""The exercise catalogue API."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.core.deps import CurrentUser
from app.modules.exercises.models import Exercise

router = APIRouter(prefix="/exercises", tags=["exercises"])


class ExerciseOut(BaseModel):
    id: str
    name: str
    body_part: str | None
    equipment: str | None
    target: str | None
    secondary_muscles: list[str]
    category: str | None
    description: str | None
    instructions: list[str]
    is_custom: bool


def exercise_out(row: Exercise) -> ExerciseOut:
    return ExerciseOut(
        id=row.id,
        name=row.name,
        body_part=row.body_part,
        equipment=row.equipment,
        target=row.target,
        secondary_muscles=row.secondary_muscles or [],
        category=row.category,
        description=row.description,
        instructions=row.instructions or [],
        is_custom=row.is_custom,
    )


@router.get("", response_model=dict)
def list_exercises(
    user: CurrentUser,
    db: Annotated[DbSession, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=80)] = None,
    body_part: Annotated[str | None, Query()] = None,
    equipment: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Search the catalogue plus the caller's own exercises."""

    stmt = select(Exercise).where(
        or_(Exercise.owner_user_id.is_(None), Exercise.owner_user_id == user.id)
    )
    if search:
        stmt = stmt.where(Exercise.name.ilike(f"%{search}%"))
    if body_part:
        stmt = stmt.where(Exercise.body_part == body_part)
    if equipment:
        stmt = stmt.where(Exercise.equipment == equipment)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Exercise.name).limit(limit).offset(offset)).all()
    return {
        "count": total,
        "limit": limit,
        "offset": offset,
        "items": [exercise_out(row) for row in rows],
    }


@router.get("/facets", response_model=dict)
def facets(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> dict:
    """The body parts and equipment the catalogue actually uses."""

    body_parts = db.scalars(
        select(Exercise.body_part).where(Exercise.body_part.is_not(None)).distinct()
    ).all()
    equipment = db.scalars(
        select(Exercise.equipment).where(Exercise.equipment.is_not(None)).distinct()
    ).all()
    return {
        "body_parts": sorted(x for x in body_parts if x),
        "equipment": sorted(x for x in equipment if x),
    }


@router.get("/{exercise_id}", response_model=ExerciseOut)
def get_exercise(
    exercise_id: str, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> ExerciseOut:
    """One exercise, catalogue or the caller's own."""

    from fastapi import HTTPException

    row = db.get(Exercise, exercise_id)
    if row is None or (row.owner_user_id is not None and row.owner_user_id != user.id):
        raise HTTPException(status_code=404, detail={"type": "urn:fu:error:not-found"})
    return exercise_out(row)


class CustomExerciseIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    body_part: str | None = None
    equipment: str | None = None
    target: str | None = None
    description: str | None = None
    instructions: list[str] = Field(default_factory=list)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ExerciseOut)
def create_exercise(
    payload: CustomExerciseIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> ExerciseOut:
    """Add an exercise of the caller's own."""

    row = Exercise(
        id=f"custom-{uuid.uuid4()}",
        owner_user_id=user.id,
        name=payload.name,
        body_part=payload.body_part,
        equipment=payload.equipment,
        target=payload.target,
        description=payload.description,
        instructions=payload.instructions,
        is_custom=True,
        source="user",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return exercise_out(row)
