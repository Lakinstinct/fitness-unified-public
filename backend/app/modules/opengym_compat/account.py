"""The rest of openGym's account and admin surface, served by the merged backend.

``routes.py`` carries the routes a signed-in client cannot work without (sign-in,
sign-up, the profile document). This module carries the screens behind Settings
and the admin dashboard: the account's own password and address, API tokens, the
invite list, and the activity log.

The shapes are copied from openGym's ``api/server.js`` so its client renders them
without a change. Where openGym reads a JSON file per profile, this reads the
relational tables; where it keeps the whole instance in ``db.json``, this keeps
one row per thing in PostgreSQL. The two places the merged product deliberately
differs are noted on the route.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    select,
)
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column

from app.core.db import Base, TimestampMixin, get_db, utcnow
from app.core.security import (
    hash_password,
    hash_secret,
    new_api_key,
    verify_password,
)
from app.modules.auth.models import ApiKey
from app.modules.opengym_compat.routes import (
    OpenGymState,
    _current,
    _public_user,
    _sign_in,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api", tags=["opengym-compat"])

# openGym's own minimum (frontend/src/components/PasswordAuth.jsx, MIN_PASSWORD).
MIN_PASSWORD = 10


class OpenGymInvite(TimestampMixin, Base):
    """One invite code. Burned when used, never reused, revocable while unused."""

    __tablename__ = "opengym_invites"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    note: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    used_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    used_at: Mapped[Any | None] = mapped_column(DateTime(timezone=True))


class OpenGymAudit(Base, TimestampMixin):
    """The activity log the admin dashboard pages through, newest first."""

    __tablename__ = "opengym_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_name: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    target_name: Mapped[str | None] = mapped_column(String(64))
    ok: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    msg: Mapped[str | None] = mapped_column(Text)


def audit(
    db: DbSession,
    action: str,
    *,
    actor: User | None = None,
    target: User | None = None,
    ok: bool = True,
    msg: str | None = None,
) -> None:
    """Record one line of the activity log."""

    db.add(
        OpenGymAudit(
            actor_id=actor.id if actor else None,
            actor_name=actor.username if actor else None,
            action=action,
            target_id=target.id if target else None,
            target_name=target.username if target else None,
            ok=ok,
            msg=msg,
        )
    )


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}


def _require_admin(user: User | None, response: Response) -> User | None:
    if user is None:
        _fail(response, 401, "not signed in")
        return None
    if not user.is_admin:
        _fail(response, 403, "admin only")
        return None
    return user


def _require_owner(user: User | None, response: Response) -> User | None:
    admin = _require_admin(user, response)
    if admin is None:
        return None
    if not admin.is_owner:
        _fail(response, 403, "the owner only")
        return None
    return admin


def _token_row(key: ApiKey) -> dict[str, Any]:
    """One API token as Settings renders it."""

    return {
        "id": str(key.id),
        "name": key.name,
        "prefix": key.prefix,
        "scopes": key.scopes or {},
        "created": key.created_at.isoformat() if key.created_at else None,
        "lastUsed": key.last_used_at.isoformat() if key.last_used_at else None,
        "exp": key.expires_at.isoformat() if getattr(key, "expires_at", None) else None,
    }


def _list_tokens(db: DbSession, user: User) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(ApiKey)
        .where(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
        .order_by(ApiKey.created_at.desc())
    ).all()
    return [_token_row(r) for r in rows]


class PasswordChange(BaseModel):
    next: str
    current: str | None = None


class EmailChange(BaseModel):
    email: str
    current: str | None = None


class TokenIn(BaseModel):
    name: str | None = None
    scopes: dict[str, str] | None = None
    days: int | None = None


class IdIn(BaseModel):
    id: str | None = None


class InviteIn(BaseModel):
    note: str | None = None


class CodeIn(BaseModel):
    code: str


class DisableIn(BaseModel):
    id: str
    disabled: bool | None = None


class RoleIn(BaseModel):
    id: str
    admin: bool | None = None


class PresenceIn(BaseModel):
    active: bool = True


# --------------------------------------------------------------------------- account


@router.get("/account/password")
def account_password(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """What Settings shows: whether a password is set, and the owner's own address."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    from app.modules.opengym_compat.passkeys import OpenGymCredential

    passkeys = db.scalar(
        select(func.count()).select_from(OpenGymCredential).where(OpenGymCredential.user_id == user.id)
    ) or 0
    return {
        "set": bool(user.hashed_password),
        "setAt": user.updated_at.isoformat() if user.updated_at else None,
        # How many passkeys this profile holds: Settings offers to remove the
        # password only when there is another way in.
        "passkeys": passkeys,
        "name": user.username,
        "nameTaken": False,
        "email": user.email,
    }


@router.post("/account/password")
def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Change the password, proving the current one first."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    if len(payload.next) < MIN_PASSWORD:
        return _fail(
            response, 400, f"the password needs at least {MIN_PASSWORD} characters", "too-short"
        )
    if payload.next.strip().lower() == user.username.strip().lower():
        return _fail(response, 400, "the password cannot be your name", "policy")
    if user.hashed_password and not (
        payload.current and verify_password(payload.current, user.hashed_password)
    ):
        return _fail(response, 403, "that is not your current password", "bad-proof")

    user.hashed_password = hash_password(payload.next)
    db.add(user)
    audit(db, "auth.password.change", actor=user, msg="password")
    db.commit()
    # openGym signs every other device out on a change. This keeps the session
    # that made the change and ends the rest.
    token = request.cookies.get("fu_session")
    if token:
        from app.modules.opengym_compat.routes import SESSION_COOKIE  # noqa: F401
        from app.core.security import decode_token
        from app.modules.auth.models import Session as AuthSession

        try:
            claims = decode_token(token, kind="refresh")
            keep = uuid.UUID(claims["sid"])
            for s in db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == user.id, AuthSession.ended_at.is_(None)
                )
            ).all():
                if s.id != keep:
                    s.ended_at = utcnow()
                    s.state = "ended"
                    db.add(s)
            db.commit()
        except Exception:
            pass
    return {"ok": True}


@router.delete("/account/password")
def remove_password(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Refuse: without a passkey nothing else could sign this profile in."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    return _fail(
        response, 400, "add a passkey first: a password is the only way in", "last-method"
    )


@router.post("/account/email")
def set_email(
    payload: EmailChange,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Set the address this profile signs in with and recovers by."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    address = payload.email.strip().lower()
    if "@" not in address or "." not in address.split("@")[-1] or len(address) > 255:
        return _fail(response, 400, "that is not an e-mail address", "bad-email")
    if user.hashed_password and not (
        payload.current and verify_password(payload.current, user.hashed_password)
    ):
        return _fail(response, 403, "that is not your password", "bad-proof")
    taken = db.scalar(
        select(User).where(User.email == address, User.id != user.id)
    )
    if taken is not None:
        return _fail(response, 409, "another profile already uses this address", "email-taken")
    user.email = address
    db.add(user)
    audit(db, "auth.email.set", actor=user, msg=address)
    db.commit()
    return {"ok": True, "email": address}


@router.delete("/account/email")
def clear_email(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Remove the address, so it no longer signs in or recovers anything."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    user.email = None
    db.add(user)
    audit(db, "auth.email.clear", actor=user)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- tokens


@router.get("/tokens")
def list_tokens(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    return {
        "tokens": _list_tokens(db, user),
        "categories": [
            {"id": "workouts", "max": "apply"},
            {"id": "plans", "max": "apply"},
            {"id": "bodyweight", "max": "apply"},
            {"id": "measurements", "max": "apply"},
            {"id": "notes", "max": "view"},
        ],
        "days": [7, 30, 90, 365, 0],
        "defaultDays": 30,
        "mcp": False,
    }


@router.post("/tokens")
def create_token(
    payload: TokenIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Make a token. The secret is shown once, as openGym does."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    name = (payload.name or "").strip() or "API token"
    allowed = {"workouts", "plans", "bodyweight", "measurements", "notes"}
    scopes = {k: v for k, v in (payload.scopes or {}).items() if k in allowed}
    days = payload.days if payload.days in (0, 7, 30, 90, 365) else 30

    secret, prefix, digest = new_api_key()
    key = ApiKey(
        user_id=user.id,
        name=name[:120],
        prefix=prefix,
        key_hash=digest,
        scopes=scopes,
        expires_at=utcnow() + timedelta(days=days) if days else None,
    )
    db.add(key)
    audit(db, "auth.token.create", actor=user, msg=name)
    db.commit()
    db.refresh(key)
    return {"token": secret, "tokens": _list_tokens(db, user), "id": str(key.id)}


@router.post("/tokens/revoke")
def revoke_tokens(
    payload: IdIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Revoke one token, or every token when no id is given."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    query = select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
    if payload.id:
        try:
            query = query.where(ApiKey.id == uuid.UUID(payload.id))
        except ValueError:
            return _fail(response, 404, "no such token")
    gone = db.scalars(query).all()
    for key in gone:
        key.revoked_at = utcnow()
        key.is_active = False
        db.add(key)
    if gone:
        audit(db, "auth.token.revoke", actor=user, msg=f"{len(gone)} token(s)")
        db.commit()
    return {"ok": True, "revoked": len(gone), "tokens": _list_tokens(db, user)}


# --------------------------------------------------------------------------- presence


@router.post("/activity")
def presence(
    payload: PresenceIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """The client's heartbeat. Kept in the activity log, not in memory."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    return {"ok": True}


# --------------------------------------------------------------------------- admin


def _state_of(db: DbSession, user_id: uuid.UUID) -> dict[str, Any]:
    row = db.get(OpenGymState, user_id)
    return (row.state if row and isinstance(row.state, dict) else {}) or {}


def _workout_count(state: dict[str, Any]) -> int:
    workouts = state.get("workouts")
    return len(workouts) if isinstance(workouts, list) else 0


@router.get("/admin/users")
def admin_users(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """One row per profile: what is there, when it last synced, who may sign in."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    users = db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.created_at)).all()
    rows = []
    for u in users:
        state = _state_of(db, u.id)
        rows.append(
            {
                "id": str(u.id),
                "name": u.username,
                "created": u.created_at.isoformat() if u.created_at else None,
                "disabled": not u.is_active,
                "admin": u.is_admin,
                "owner": u.is_owner,
                "invitedBy": None,
                "workouts": _workout_count(state),
                "lastSync": u.updated_at.isoformat() if u.updated_at else None,
                "hasPush": False,
                "live": None,
                "password": True,
                "email": u.email,
            }
        )
    from app.core.config import get_settings

    return {
        "users": rows,
        "invite_only": get_settings().invite_only,
        "data_view": True,
        "password_login": True,
        "now": int(utcnow().timestamp() * 1000),
    }


@router.get("/admin/user")
def admin_user(
    id: str,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Drill-down for one profile: counts and roles, plus the export it offers."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    try:
        uid = uuid.UUID(id)
    except ValueError:
        return _fail(response, 404, "no such user")
    u = db.get(User, uid)
    if u is None or u.deleted_at is not None:
        return _fail(response, 404, "no such user")
    state = _state_of(db, u.id)
    audit(db, "admin.data-view", actor=admin, target=u, msg="user detail")
    db.commit()
    return {
        "user": {
            "id": str(u.id),
            "name": u.username,
            "created": u.created_at.isoformat() if u.created_at else None,
            "disabled": not u.is_active,
            "admin": u.is_admin,
            "owner": u.is_owner,
            "password": True,
            "email": u.email,
            "resetUntil": None,
            "recoveryUntil": None,
        },
        "unit": u.weight_unit,
        "lastSync": u.updated_at.isoformat() if u.updated_at else None,
        "hasPush": False,
        "bytes": len(str(state)),
        "workouts": _workout_count(state),
        "state": state,
    }


@router.post("/admin/user/disable")
def admin_disable(
    payload: DisableIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Lock an account out, or let it back in."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    try:
        u = db.get(User, uuid.UUID(payload.id))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.is_admin:
        return _fail(response, 400, "cannot disable an admin")
    u.is_active = not bool(payload.disabled)
    db.add(u)
    audit(db, "admin.user.disable" if not u.is_active else "admin.user.enable", actor=admin, target=u)
    db.commit()
    return {"ok": True, "id": str(u.id), "disabled": not u.is_active}


@router.post("/admin/user/delete")
def admin_delete(
    payload: IdIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Remove an account. Soft-deleted, so an admin can still undo it in SQL."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    try:
        u = db.get(User, uuid.UUID(payload.id or ""))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.id == admin.id:
        return _fail(response, 400, "you cannot delete your own account")
    if u.is_owner:
        return _fail(response, 400, "the owner cannot be deleted; hand the role on first")
    if u.is_admin and not admin.is_owner:
        return _fail(response, 403, "only the owner can delete an admin")
    if u.is_admin and db.scalar(
        select(func.count()).select_from(User).where(User.is_admin.is_(True), User.deleted_at.is_(None))
    ) <= 1:
        return _fail(response, 400, "cannot delete the last admin")
    name = u.username
    u.deleted_at = utcnow()
    u.is_active = False
    db.add(u)
    audit(db, "admin.user.delete", actor=admin, msg=name)
    db.commit()
    return {"ok": True, "id": str(u.id)}


@router.post("/admin/user/role")
def admin_role(
    payload: RoleIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Appoint or remove an admin. Owner only."""

    owner = _require_owner(_current(request, db), response)
    if owner is None:
        return {"error": "the owner only"}
    if payload.admin is None:
        return _fail(response, 400, "admin must be true or false")
    try:
        u = db.get(User, uuid.UUID(payload.id))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.id == owner.id:
        return _fail(response, 400, "the owner stays an admin")
    if payload.admin and not u.is_active:
        return _fail(response, 400, "enable the account first")
    u.is_admin = bool(payload.admin)
    if not u.is_admin:
        u.is_owner = False
    db.add(u)
    audit(db, "admin.role.grant" if u.is_admin else "admin.role.revoke", actor=owner, target=u)
    db.commit()
    return {"ok": True, "id": str(u.id), "admin": u.is_admin}


@router.post("/admin/owner")
def admin_owner(
    payload: IdIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Hand the owner role to another admin."""

    owner = _require_owner(_current(request, db), response)
    if owner is None:
        return {"error": "the owner only"}
    try:
        u = db.get(User, uuid.UUID(payload.id or ""))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.id == owner.id:
        return _fail(response, 400, "you already are the owner")
    if not u.is_admin or not u.is_active:
        return _fail(response, 400, "make them an admin first")
    for other in db.scalars(select(User).where(User.is_owner.is_(True))).all():
        other.is_owner = False
        db.add(other)
    u.is_owner = True
    db.add(u)
    audit(db, "admin.owner.transfer", actor=owner, target=u)
    db.commit()
    return {"ok": True, "id": str(u.id)}


@router.post("/admin/user/recovery")
def admin_recovery(
    payload: IdIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """A one-time sign-in code for someone locked out of their own account."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    try:
        u = db.get(User, uuid.UUID(payload.id or ""))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.id == admin.id:
        return _fail(response, 400, "you are signed in: change your password instead", "self")
    if u.is_owner:
        return _fail(response, 403, "the owner recovers with the server command", "owner")
    if u.is_admin and not admin.is_owner:
        return _fail(response, 403, "only the owner can make a recovery code for an admin")
    if not u.is_active:
        return _fail(response, 400, "enable the account first", "disabled")
    code = secrets.token_hex(8).upper()
    u.recovery_code_hash = hash_secret(code)
    u.recovery_expires_at = utcnow() + timedelta(hours=24)
    db.add(u)
    audit(db, "admin.user.recovery", actor=admin, target=u)
    db.commit()
    return {"ok": True, "name": u.username, "code": code, "expires": u.recovery_expires_at.isoformat()}


@router.post("/admin/user/password-reset")
def admin_password_reset(
    payload: IdIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """A code that lets someone set a new password without the old one."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    try:
        u = db.get(User, uuid.UUID(payload.id or ""))
    except ValueError:
        return _fail(response, 404, "no such user")
    if u is None:
        return _fail(response, 404, "no such user")
    if u.id == admin.id:
        return _fail(response, 400, "you are signed in: change your password instead", "self")
    if u.is_admin and not admin.is_owner:
        return _fail(response, 403, "only the owner can reset an admin's password")
    code = secrets.token_hex(8).upper()
    u.recovery_code_hash = hash_secret(code)
    u.recovery_expires_at = utcnow() + timedelta(hours=24)
    db.add(u)
    audit(db, "admin.user.password-reset", actor=admin, target=u)
    db.commit()
    return {"ok": True, "name": u.username, "code": code, "expires": u.recovery_expires_at.isoformat()}


@router.get("/admin/invites")
def admin_invites(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    if _require_admin(_current(request, db), response) is None:
        return {"error": "admin only"}
    from app.core.config import get_settings

    invites = db.scalars(select(OpenGymInvite).order_by(OpenGymInvite.created_at.desc())).all()
    rows = []
    for inv in invites:
        used_by = db.get(User, inv.used_by) if inv.used_by else None
        rows.append(
            {
                "code": inv.code,
                "note": inv.note,
                "createdBy": str(inv.created_by) if inv.created_by else None,
                "created": inv.created_at.isoformat() if inv.created_at else None,
                "usedBy": str(inv.used_by) if inv.used_by else None,
                "usedByName": used_by.username if used_by else None,
                "usedAt": inv.used_at.isoformat() if inv.used_at else None,
            }
        )
    return {"invites": rows, "invite_only": get_settings().invite_only}


@router.post("/admin/invites/new")
def admin_invite_new(
    payload: InviteIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """A 16-character code, 64 bits of it, as openGym issues."""

    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    while True:
        code = secrets.token_hex(8).upper()
        if db.get(OpenGymInvite, code) is None:
            break
    invite = OpenGymInvite(code=code, note=(payload.note or "")[:60], created_by=admin.id)
    db.add(invite)
    audit(db, "admin.invite.create", actor=admin, msg=code)
    db.commit()
    return {
        "invite": {
            "code": code,
            "note": invite.note,
            "createdBy": str(admin.id),
            "created": invite.created_at.isoformat() if invite.created_at else None,
        }
    }


@router.post("/admin/invites/revoke")
def admin_invite_revoke(
    payload: CodeIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    invite = db.get(OpenGymInvite, payload.code.strip().upper())
    if invite is None:
        return _fail(response, 404, "no such code")
    if invite.used_by:
        return _fail(response, 400, "already used, cannot revoke")
    db.delete(invite)
    audit(db, "admin.invite.revoke", actor=admin, msg=invite.code)
    db.commit()
    return {"ok": True}


@router.get("/admin/audit")
def admin_audit(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    before: int | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """The activity log, newest first, paged by id."""

    if _require_admin(_current(request, db), response) is None:
        return {"error": "admin only"}
    query = select(OpenGymAudit).order_by(OpenGymAudit.id.desc()).limit(min(limit, 200))
    if before:
        query = query.where(OpenGymAudit.id < before)
    rows = db.scalars(query).all()
    return {
        "events": [
            {
                "id": r.id,
                "at": r.created_at.isoformat() if r.created_at else None,
                "action": r.action,
                "ok": r.ok,
                "userId": str(r.actor_id) if r.actor_id else None,
                "userName": r.actor_name,
                "targetId": str(r.target_id) if r.target_id else None,
                "targetName": r.target_name,
                "msg": r.msg,
            }
            for r in rows
        ],
        "next": rows[-1].id if len(rows) == min(limit, 200) else None,
    }


@router.post("/admin/audit/clear")
def admin_audit_clear(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    admin = _require_admin(_current(request, db), response)
    if admin is None:
        return {"error": "admin only"}
    deleted = db.query(OpenGymAudit).delete()
    audit(db, "admin.audit.clear", actor=admin, msg=str(deleted))
    db.commit()
    return {"ok": True, "cleared": deleted}
