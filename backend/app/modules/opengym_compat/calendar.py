"""The calendar feed: his plan and his finished sessions, in any calendar app.

openGym offers a read-only .ics address per profile, and its Settings has the row
that shows it and can renew it. This is that, built from the merged database rather
than from openGym's document, because the plan and the sessions live there.

The address carries a token, because a calendar app cannot sign in. That token is
stored in the clear on purpose: the address has to be shown again every time the
user looks at it, so it cannot be a hash, and it is the only secret in this module.
It reads the plan and (optionally) finished sessions, nothing else, and renewing it
retires the old one at once. `docs/ARCHITECTURE.md` records the trade.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import Boolean, DateTime, ForeignKey, String, select
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column

from app.core.db import Base, TimestampMixin, get_db, utcnow
from app.modules.opengym_compat.routes import _current
from app.modules.training.models import Routine, RoutineDay, WorkoutSession
from app.modules.users.models import User

router = APIRouter(prefix="/api", tags=["opengym-calendar"])

WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


class OpenGymCalendar(TimestampMixin, Base):
    """One profile's feed address, and what it may show."""

    __tablename__ = "opengym_calendars"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    # openGym's own switch: `done` adds finished workouts to the plan.
    done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}


def _url(request: Request, token: str) -> str:
    host = request.headers.get("host") or request.url.netloc
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{scheme}://{host}/api/calendar.ics?token={token}"


def _view(request: Request, row: OpenGymCalendar | None) -> dict[str, Any]:
    if row is None:
        return {"on": False}
    return {
        "on": True,
        "id": str(row.user_id),
        "done": row.done,
        "created": row.created_at.isoformat() if row.created_at else None,
        "used": row.last_used_at.isoformat() if row.last_used_at else None,
        "url": _url(request, row.token),
    }


class CalendarIn(BaseModel):
    done: bool | None = None
    renew: bool | None = None


@router.get("/calendar")
def get_calendar(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    return _view(request, db.get(OpenGymCalendar, user.id))


@router.post("/calendar")
def set_calendar(
    payload: CalendarIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Switch the feed on, change what it shows, or make a new address."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = db.get(OpenGymCalendar, user.id)
    done = bool(payload.done)
    if row is None or payload.renew:
        row = row or OpenGymCalendar(user_id=user.id)
        row.token = secrets.token_urlsafe(32)
        row.done = done
        db.add(row)
    else:
        row.done = done
        db.add(row)
    db.commit()
    db.refresh(row)
    return _view(request, row)


@router.delete("/calendar")
def revoke_calendar(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Turn the feed off: the old address stops answering at once."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = db.get(OpenGymCalendar, user.id)
    if row is not None:
        db.delete(row)
        db.commit()
    return {"ok": True, "on": False}


@router.post("/calendar/revoke")
def revoke_calendar_post(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """The same switch as DELETE /calendar: openGym's client asks for it with a POST and no body."""

    return revoke_calendar(request, response, db)


def _ics_time(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _ics_date(day: date) -> str:
    return day.strftime("%Y%m%d")


def _escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> str:
    """RFC 5545 wants lines under 75 octets, folded with a leading space."""

    raw = line.encode("utf-8")
    if len(raw) <= 74:
        return line
    out, current = [], b""
    for char in line:
        piece = char.encode("utf-8")
        if len(current) + len(piece) > 73:
            out.append(current.decode("utf-8"))
            current = b" " + piece
        else:
            current += piece
    out.append(current.decode("utf-8"))
    return "\r\n".join(out)


def _feed(db: DbSession, user: User, done: bool, now: datetime) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Fitness Unified//Plan//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(user.username + ' training')}",
    ]

    # The plan: one weekly recurring event per scheduled day, so a calendar app
    # shows what is coming without this server sending anything.
    routines = db.scalars(
        select(Routine).where(Routine.user_id == user.id, Routine.deleted_at.is_(None))
    ).all()
    for routine in routines:
        if routine.schedule != "weekday":
            continue
        days = db.scalars(
            select(RoutineDay).where(
                RoutineDay.routine_id == routine.id, RoutineDay.deleted_at.is_(None)
            )
        ).all()
        for day in days:
            weekday = WEEKDAYS[day.weekday % 7] if day.weekday is not None else "MO"
            # The next occurrence of that weekday, at 18:00 local-agnostic UTC, so the
            # event exists in the calendar app's own time zone rather than drifting.
            today = now.date()
            ahead = (day.weekday - today.weekday()) % 7 if day.weekday is not None else 0
            start = datetime.combine(today + timedelta(days=ahead), time(18, 0), tzinfo=timezone.utc)
            lines += [
                "BEGIN:VEVENT",
                f"UID:{routine.id}-{day.id}@fitness-unified",
                f"DTSTAMP:{_ics_time(now)}",
                f"DTSTART:{_ics_time(start)}",
                f"DTEND:{_ics_time(start + timedelta(hours=1))}",
                f"RRULE:FREQ=WEEKLY;BYDAY={weekday}",
                f"SUMMARY:{_escape(f'{routine.name}: {day.name}')}",
                "TRANSP:TRANSPARENT",
                "END:VEVENT",
            ]

    # What he actually did, when the profile asked for it.
    if done:
        since = now - timedelta(days=180)
        sessions = db.scalars(
            select(WorkoutSession)
            .where(
                WorkoutSession.user_id == user.id,
                WorkoutSession.deleted_at.is_(None),
                WorkoutSession.started_at >= since,
            )
            .order_by(WorkoutSession.started_at.desc())
            .limit(200)
        ).all()
        for session in sessions:
            end = session.ended_at or (session.started_at + timedelta(hours=1))
            lines += [
                "BEGIN:VEVENT",
                f"UID:{session.id}@fitness-unified",
                f"DTSTAMP:{_ics_time(now)}",
                f"DTSTART:{_ics_time(session.started_at)}",
                f"DTEND:{_ics_time(end)}",
                f"SUMMARY:{_escape(session.name)}",
                "END:VEVENT",
            ]

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


@router.get("/calendar.ics", response_class=PlainTextResponse)
def calendar_feed(
    token: str,
    db: Annotated[DbSession, Depends(get_db)],
) -> PlainTextResponse:
    """The feed itself. No session: the token in the address is the credential."""

    row = db.scalar(select(OpenGymCalendar).where(OpenGymCalendar.token == token))
    if row is None:
        return PlainTextResponse("not found\n", status_code=404)
    user = db.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        return PlainTextResponse("not found\n", status_code=404)
    row.last_used_at = utcnow()
    db.add(row)
    db.commit()
    body = _feed(db, user, row.done, utcnow())
    return PlainTextResponse(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="fitness-unified.ics"'},
    )
