"""openGym's own front end, served by the merged backend.

openGym's SPA keeps a profile's whole plan and history in one document and syncs
it with ``GET/PUT /api/data`` plus a cheap ``GET /api/data/rev`` poll. Rather than
rewrite 441k lines of React against a new data model, this compatibility layer
stores that document per user in PostgreSQL and serves openGym's real front end
unmodified. The relational tables under ``/api/v1`` stay the domain model for
everything the merged product adds (activity import, sync, Endurain's features),
and the two are reconciled by a later milestone rather than faked now.

The contract below is copied from openGym's own server, so its client cannot tell
the difference: the same routes, the same cookie, the same response shapes.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import JSON, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column

from app.core.config import get_settings
from app.core.db import Base, TimestampMixin, get_db, utcnow
from app.core.security import create_token, decode_token, hash_password, hash_secret, verify_password
from app.modules.auth.models import Session as AuthSession
from app.modules.sharing.models import ShareGrant
from app.modules.users.models import User

SESSION_COOKIE = "fu_session"


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}

router = APIRouter(prefix="/api", tags=["opengym-compat"])


class OpenGymState(TimestampMixin, Base):
    """One profile's openGym document, exactly as its client wrote it."""

    __tablename__ = "opengym_states"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    rev: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wid: Mapped[str | None] = mapped_column(String(64))
    state: Mapped[dict | None] = mapped_column(JSON)


def _public_user(user: User) -> dict[str, Any]:
    """openGym's own user shape."""

    return {"id": str(user.id), "name": user.username, "admin": user.is_admin}


def _current(request: Request, db: DbSession) -> User | None:
    """Resolve the signed-in user from the session cookie."""

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        claims = decode_token(token, kind="refresh")
    except Exception:
        return None
    session = db.get(AuthSession, uuid.UUID(claims["sid"]))
    if session is None or session.ended_at is not None:
        return None
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    return user


def _sign_in(db: DbSession, user: User, response: Response) -> str:
    """Create a session and return the cookie value."""

    session = AuthSession(user_id=user.id, client_type="web", state="active")
    db.add(session)
    db.commit()
    db.refresh(session)
    token = create_token(
        kind="refresh",
        subject=str(user.id),
        session_id=str(session.id),
        client_type="web",
        expires_in=timedelta(days=get_settings().refresh_token_days),
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=get_settings().refresh_token_days * 86400,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return token


class Credentials(BaseModel):
    name: str
    password: str
    # openGym's invite-only instance: the code an admin made. Ignored when the
    # instance is open, which is how it ships.
    invite: str | None = None


@router.post("/login/password")
def login_password(
    payload: Credentials,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Sign in with a name and a password, as openGym's client does."""

    user = db.scalar(
        select(User).where(
            (User.username == payload.name) | (User.email == payload.name)
        )
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        response.status_code = 401
        return {"error": "wrong name or password", "code": "bad-credentials"}
    if not user.is_active:
        response.status_code = 403
        return {"error": "this account has been disabled", "code": "disabled"}

    user.last_login_at = utcnow()
    db.add(user)
    db.commit()
    _sign_in(db, user, response)
    return {"user": _public_user(user)}


@router.post("/register/password")
def register_password(
    payload: Credentials,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Create the account, then sign it in."""

    name = payload.name.strip()
    if len(name) < 3:
        response.status_code = 400
        return {"error": "name required", "code": "missing"}
    if len(payload.password) < 8:
        response.status_code = 400
        return {"error": "the password needs at least 8 characters", "code": "too-short"}
    if db.scalar(select(User).where(User.username == name)) is not None:
        response.status_code = 409
        return {"error": "that name is taken", "code": "name-taken"}

    from app.core.config import get_settings
    from app.modules.opengym_compat.account import OpenGymInvite, audit

    # The first account bootstraps the instance, so an invite-only server still
    # lets its owner in.
    first = db.scalar(select(User).limit(1)) is None

    invite = None
    if get_settings().invite_only and not first:
        code = (payload.invite or "").strip().upper()
        invite = db.get(OpenGymInvite, code) if code else None
        if invite is None or invite.used_by is not None:
            response.status_code = 403
            return {"error": "this instance is invite-only", "code": "invite"}

    user = User(
        username=name,
        hashed_password=hash_password(payload.password),
        is_admin=first,
        # The first account owns the instance: it is the only one that may
        # appoint or remove admins, as openGym's owner is.
        is_owner=first,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    if invite is not None:
        invite.used_by = user.id
        invite.used_at = utcnow()
        db.add(invite)
    audit(db, "auth.register.ok", actor=user, msg=invite.code if invite else "password")
    db.commit()
    _sign_in(db, user, response)
    return {"user": _public_user(user)}


class ResetIn(BaseModel):
    """A one-time code an admin made, and the password to set with it."""

    name: str
    code: str
    # openGym's client sends the new password as `next`.
    next: str | None = None


@router.post("/login/password-reset")
def login_password_reset(
    payload: ResetIn,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Redeem the code from Admin → password reset, then sign in.

    openGym has no mail: a locked-out account is recovered with a code an admin hands over, which
    is what "Lost access?" -> "I have a code" on the sign-in screen redeems. The code is spent on
    use, and the password it sets replaces the old one at once.
    """

    user = db.scalar(
        select(User).where((User.username == payload.name) | (User.email == payload.name))
    )
    if user is None or not user.recovery_code_hash:
        # One answer for "no such name" and "no code outstanding", so the screen cannot be used to
        # find out which names exist.
        response.status_code = 400
        return {"error": "that code is not valid", "code": "code"}
    if user.recovery_expires_at is None or user.recovery_expires_at < utcnow():
        response.status_code = 400
        return {"error": "that code has expired, ask for a new one", "code": "expired"}
    if hash_secret(payload.code.strip().upper()) != user.recovery_code_hash:
        response.status_code = 400
        return {"error": "that code is not valid", "code": "code"}
    if not user.is_active:
        response.status_code = 403
        return {"error": "this account has been disabled", "code": "disabled"}
    if len(payload.next or "") < 8:
        response.status_code = 400
        return {"error": "the password needs at least 8 characters", "code": "too-short"}

    user.hashed_password = hash_password(payload.next)
    user.recovery_code_hash = None
    user.recovery_expires_at = None
    db.add(user)
    db.commit()
    db.refresh(user)
    _sign_in(db, user, response)
    return {"user": _public_user(user)}


class DeleteAccountIn(BaseModel):
    """The name typed back, and the proof it is the account's owner asking.

    The proof arrives as ``current`` from the app's ProveOwner step, the same shape every other
    "confirm it is you" call sends, and as ``password`` from a script or a curl. Both are read,
    because they are the same password and the screen was sending a field the route never looked
    at: the delete went out with no proof and was refused as if the person had typed nothing.
    """

    name: str
    password: str | None = None
    current: str | None = None


@router.post("/account/delete")
def delete_own_account(
    payload: DeleteAccountIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """A member deleting their own account: soft-deleted, as an admin's delete is.

    The name has to be typed back and the password given, so a stray tap or a borrowed session
    cannot end an account. The owner cannot delete itself (hand the role on first), and neither
    can the last admin. Every session ends, which is what "Delete my account" in Settings
    promises.
    """

    from app.modules.opengym_compat.account import audit

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in", "code": "unauthorized"}
    if (payload.name or "").strip().lower() != user.username.lower():
        return _fail(response, 400, "type your name exactly to confirm", "name")
    given = payload.password or payload.current
    if not given:
        # openGym's screen can also prove it with a passkey; that ceremony is not wired here, and
        # saying so is better than deleting an account on a name alone.
        return _fail(response, 400, "confirm with your password", "proof")
    if not verify_password(given, user.hashed_password):
        return _fail(response, 400, "that password is wrong", "proof")
    if user.is_owner:
        return _fail(response, 400, "the owner cannot delete this account; hand the role on first", "owner")
    if user.is_admin and db.scalar(
        select(func.count()).select_from(User).where(User.is_admin.is_(True), User.deleted_at.is_(None))
    ) <= 1:
        return _fail(response, 400, "this is the last admin", "last-admin")

    name = user.username
    user.deleted_at = utcnow()
    user.is_active = False
    db.add(user)
    for session in db.scalars(
        select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.ended_at.is_(None))
    ).all():
        session.ended_at = utcnow()
        session.state = "ended"
        db.add(session)
    audit(db, "account.delete.self", actor=user, msg=name)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, bool]:
    """End the session behind the cookie."""

    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            claims = decode_token(token, kind="refresh")
            session = db.get(AuthSession, uuid.UUID(claims["sid"]))
            if session is not None:
                session.ended_at = utcnow()
                session.state = "ended"
                db.add(session)
                db.commit()
        except Exception:
            pass
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/logout/all")
def logout_all(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """End every session this account has, the one asking included: "sign out everywhere".

    openGym's Settings offers it after a password change. Each session is marked ended rather
    than deleted, so the record of it survives the sign-out, and the cookie goes as well.
    """

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in", "code": "unauthorized"}
    ended = 0
    for session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.ended_at.is_(None)
        )
    ).all():
        session.ended_at = utcnow()
        session.state = "ended"
        db.add(session)
        ended += 1
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "ended": ended}


@router.get("/me")
def me(request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """Who is signed in."""

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}
    return {"user": _public_user(user)}


def _oidc_public() -> dict[str, Any] | None:
    """What the sign-in screen needs to show the SSO button, if anything."""

    from app.modules.opengym_compat.oidc import public_config

    return public_config()


def _coach_http_get(url: str, headers: dict[str, str], timeout: float) -> Any:
    """One short GET to the Coach service. Its own function so tests can stand in."""

    import httpx

    return httpx.get(url, headers=headers, timeout=timeout)


def _coach_config() -> dict[str, Any] | None:
    """What the Coach service says about itself, or None when there is no service.

    openGym's client shows the Coach only when this is present, so an instance with
    no Coach looks exactly as it did before the feature existed, and an instance
    with one gets its entry without a reload of anything.
    """

    settings = get_settings()
    if not settings.coach_url:
        return None
    try:
        answer = _coach_http_get(
            f"{settings.coach_url.rstrip('/')}/api/coach/public-config",
            {"x-fu-secret": settings.coach_secret},
            2.0,
        )
        if answer.status_code != 200:
            return None
        return answer.json().get("coach")
    except Exception:  # noqa: BLE001 - a service that is down is simply not there
        return None


def _trainer_roles(db: DbSession, user: User) -> dict[str, bool]:
    """The trainer roles this account holds.

    A trainer is someone at least one member has connected to, so the dashboard appears
    the first time a member says yes and never before. Gym leads are phase 4, so lead is
    always false; the screens read it and show no gym surfaces until it is true.
    """

    row = db.execute(
        select(ShareGrant.id).where(
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.kind == "trainer",
            ShareGrant.status == "active",
        ).limit(1)
    ).first()
    return {"trainer": row is not None, "lead": False}


@router.get("/config")
def config(request: Request, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """What the sign-in screen and the boot read."""

    user = _current(request, db)
    settings = get_settings()
    coach = _coach_config() if user is not None else None
    return {
        "invite_only": False,
        "allow_guest": False,
        "signed_in": user is not None,
        "password_login": True,
        # The merged backend reads a plain JSON body on the data routes.
        "gzip_body": False,
        # Present only when a Coach service is configured and connected.
        **({"coach": coach} if coach else {}),
        # Present only when an identity provider is configured: openGym's client
        # shows its SSO button on this key alone.
        **({"oidc": _oidc_config} if (_oidc_config := _oidc_public()) else {}),
        # What this server does not implement, so the app can leave out the controls that would
        # answer 404 instead of drawing them. The client hides what is false here
        # (web/src/lib/build-caps.js setServerFeatures); a key it does not know keeps the
        # build's own default, so an older client cannot be told to show more than it has.
        "features": {
            # /api/integrations* (webhooks, Strava, WebDAV, Hevy) are not built.
            "integrations": False,
            # /api/watch* lives on another branch, not here.
            "watch": False,
            # /api/shared* (sharing, the inbox, what a connection sees) is not started.
            "sharing": False,
            # /api/admin/gyms* and /api/gym* (multi-gym administration) are not started.
            "gyms": False,
            # /api/account/device-link and /api/device-link/* are not served: the passkey
            # ceremony that adds a second device has no server half yet.
            "pairing": False,
        },
        # Trainers and gyms (docs/TRAINERS.md): only to a session and only when on, so the
        # app shows no trace of the feature anywhere else. `roles` decides whether the
        # trainer dashboard appears; every trainer route checks the grant again anyway.
        **({"trainers": {"on": True, "leadAccess": "row", "roles": _trainer_roles(db, user)}}
           if (settings.trainers and user is not None) else {}),
    }


@router.get("/watch/events")
def watch_events(request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """openGym's watch relay, answered honestly: nothing is paired.

    The relay is openGym's server-side half of its watch app, which this build does
    not run (the Android shell owns the watch side). Its client polls this while a
    page is open, so an empty answer keeps the console quiet and tells the app the
    truth - no watch is paired - instead of leaving a 404 in every session.
    """

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}
    return {"events": [], "paired": 0, "seen": 0}


@router.get("/data")
def get_data(request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """The profile's document."""

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}
    row = db.get(OpenGymState, user.id)
    if row is None:
        return {"state": None, "rev": 0}
    return {"state": row.state, "rev": row.rev}


@router.get("/data/rev")
def get_rev(request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """Just the revision, which the client polls while it is open."""

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}
    row = db.get(OpenGymState, user.id)
    if row is None:
        return {"rev": 0}
    return {"rev": row.rev, **({"wid": row.wid} if row.wid else {})}


class StateIn(BaseModel):
    state: dict[str, Any]
    base: int | None = None


@router.put("/data")
def put_data(
    payload: StateIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Replace the profile's document and bump its revision."""

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}

    row = db.get(OpenGymState, user.id)
    if row is None:
        row = OpenGymState(user_id=user.id, rev=0, state={})
        db.add(row)
    state = dict(payload.state)
    state.pop("_rev", None)
    state.pop("_ts", None)
    row.rev = (row.rev or 0) + 1
    row.state = state
    row.wid = uuid.uuid4().hex[:16]
    db.add(row)
    db.commit()
    return {"rev": row.rev, "wid": row.wid}
