"""Sharing with a trainer: openGym's ``/api/sharing`` and ``/api/trainer``.

A port of ``api/trainers/routes.js`` and the member half of its store, minus gyms,
which are phase 4 (``docs/SHARING.md``). The response shapes are upstream's,
because openGym's own member screens read them as written: ``connections``,
``consent``, ``defaults``, ``log``, ``nextBefore``. Where this build has no
counterpart yet it answers with the empty value upstream would send (``gyms: []``,
``leadOnly: []``, ``gym: null``) rather than leaving the key out.

What upstream does in a different place, and why:

- upstream keeps a member's grants, consents and log in JSON files beside the
  profile document, so a sync merge never touches them. Here they are rows, and the
  log is a table, which is the same guarantee with a foreign key on it;
- upstream spends an account budget on every route (``budgets.js``). This build has
  no budgets module yet, so a wrong code is counted and paused per account and per
  address in memory, which is enough to stop a guesser and is named as a limit in
  ``docs/SHARING.md``;
- upstream reads its own session cookie. This reads the same cookie and also
  accepts the merged API's bearer token, because the phone and the tests use one.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.core.deps import _user_from_access_token
from app.modules.opengym_compat.routes import SESSION_COOKIE, _current
from app.modules.sharing.codes import code_hash, make_code, new_id, normalize_code
from app.modules.sharing.consent import consent_current, consent_hash, current_consent, language_of
from app.modules.sharing.ops import OP_CATEGORY, apply_ops, apply_restores, fingerprint_of
from app.modules.sharing.scopes import rank
from app.modules.sharing.models import ShareChange, ShareCode, ShareConsent, ShareGrant, ShareInbox, ShareLogEntry
from app.modules.sharing.scopes import (
    CATEGORY_IDS,
    TRAINER_DEFAULTS,
    clean_scopes,
    lead_mode_of,
    shares_nothing,
)
from app.modules.users.models import User

router = APIRouter(tags=["sharing"])

Db = Annotated[DbSession, Depends(get_db)]

CODE_DAYS = 7
CODE_MAX_USES = 200
LEAD_MODE = "row"
LOG_KEEP_DAYS = 365
LOG_MAX_ENTRIES = 5000

# A wrong code costs the address and the account. In memory on purpose: it is a
# brake on guessing, not a record of anyone.
_FAILS: dict[str, list[float]] = {}
_FAIL_WINDOW = 600.0
_FAIL_LIMIT = 8


def _fail(status: int, error: str, code: str, **extra: Any) -> JSONResponse:
    """openGym's refusal shape: a message, a machine code, and whatever the screen needs."""

    return JSONResponse(status_code=status, content={"error": error, "code": code, **extra})


def _ms(value: datetime | None) -> int | None:
    return None if value is None else int(value.timestamp() * 1000)


def _now() -> datetime:
    return utcnow()


def _user(request: Request, db: DbSession) -> User | None:
    """The signed-in user: openGym's cookie first, then the merged API's token."""

    user = _current(request, db)
    if user is not None:
        return user
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        try:
            user, _ = _user_from_access_token(db, header.split(" ", 1)[1].strip())
        except Exception:
            return None
        return user
    return None


def _require(request: Request, db: DbSession) -> User | JSONResponse:
    user = _user(request, db)
    if user is None:
        return _fail(401, "not signed in", "not-signed-in")
    return user


def _person(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {"id": str(user.id), "name": user.username}


def _self(user: User) -> dict[str, Any]:
    return {"kind": "self", "id": str(user.id), "name": user.username}


def _peer_trainer(user: User) -> dict[str, Any]:
    return {"kind": "trainer", "id": str(user.id), "name": user.username}


def _paused(grant: ShareGrant, trainer: User | None) -> str | None:
    """Whether a grant does anything right now, and if not why. The member sees "paused"."""

    if grant.status != "active":
        return None
    if grant.kind == "trainer" and (trainer is None or not trainer.is_trainer):
        return "not-trainer"
    return None


# --------------------------------------------------------------------------- log


def _append_log(db: DbSession, member_id: uuid.UUID, ev: str, **fields: Any) -> ShareLogEntry:
    entry = ShareLogEntry(
        id=new_id("l_"),
        member_id=member_id,
        at=_now(),
        ev=ev,
        actor=fields.get("actor"),
        peer=fields.get("peer"),
        cat=fields.get("cat"),
        grant_id=fields.get("grant_id"),
        day=fields.get("day"),
        n=fields.get("n"),
        last=fields.get("last"),
        msg=fields.get("msg"),
    )
    db.add(entry)
    return entry


def _trim_log(db: DbSession, member_id: uuid.UUID) -> None:
    """Retention: a year of lines, and never more than five thousand of them."""

    rows = db.scalars(
        select(ShareLogEntry)
        .where(ShareLogEntry.member_id == member_id)
        .order_by(ShareLogEntry.at.desc())
        .offset(LOG_MAX_ENTRIES)
        .limit(200)
    ).all()
    for row in rows:
        db.delete(row)


def _log_row(entry: ShareLogEntry) -> dict[str, Any]:
    row: dict[str, Any] = {"id": entry.id, "at": _ms(entry.at), "ev": entry.ev}
    for key, value in (("actor", entry.actor), ("peer", entry.peer), ("cat", entry.cat), ("grantId", entry.grant_id)):
        if value:
            row[key] = value
    if entry.day:
        row["day"] = entry.day
    if entry.n is not None:
        row["n"] = entry.n
    if entry.last:
        row["last"] = _ms(entry.last)
    if entry.msg:
        row["msg"] = entry.msg
    return row


def _grant_row(grant: ShareGrant, trainer: User | None) -> dict[str, Any]:
    return {
        "id": grant.id,
        "status": grant.status,
        "paused": _paused(grant, trainer),
        "scopes": grant.scopes,
        "since": _ms(grant.created_at),
        "updated": _ms(grant.updated_at),
        "trainer": _person(trainer),
        # Gyms are phase 4; the key stays so the member screen's shape does not change.
        "gym": None,
        "lead": None,
    }


# ------------------------------------------------------------------------ codes


def _guard_code(address: str, user: User) -> int:
    """How long this address or account must wait, in seconds. Zero means go ahead."""

    now = _now().timestamp()
    for key in (f"a:{address}", f"u:{user.id}"):
        hits = [t for t in _FAILS.get(key, []) if now - t < _FAIL_WINDOW]
        _FAILS[key] = hits
        if len(hits) >= _FAIL_LIMIT:
            return int(_FAIL_WINDOW - (now - hits[0])) + 1
    return 0


def _code_failed(address: str, user: User) -> None:
    now = _now().timestamp()
    for key in (f"a:{address}", f"u:{user.id}"):
        _FAILS.setdefault(key, []).append(now)


def _code_ok(user: User) -> None:
    _FAILS.pop(f"u:{user.id}", None)


def _find_code(db: DbSession, typed: Any) -> ShareCode | None:
    """The live code a typed one stands for, or None. Never says why it is not good."""

    normalized = normalize_code(typed)
    if not normalized:
        return None
    row = db.scalar(select(ShareCode).where(ShareCode.code_hash == code_hash(normalized)))
    if row is None or row.revoked_at is not None or row.expires_at <= _now() or row.uses >= row.max_uses:
        return None
    return row


def _lookup(
    db: DbSession, request: Request, user: User, typed: Any
) -> ShareCode | JSONResponse:
    address = request.client.host if request.client else "?"
    wait = _guard_code(address, user)
    if wait:
        return JSONResponse(
            status_code=429,
            content={"error": "too many wrong codes, try again later", "code": "code-paused", "retryAfter": wait},
            headers={"Retry-After": str(wait)},
        )
    code = _find_code(db, typed)
    owner = db.get(User, code.owner_id) if code is not None else None
    # An owner who is gone, disabled or no longer a trainer makes the code as dead as
    # an expired one.
    if code is None or owner is None or not owner.is_active or not owner.is_trainer:
        _code_failed(address, user)
        return _fail(404, "that code is wrong, used up or expired", "code-invalid")
    _code_ok(user)
    return code


# ----------------------------------------------------------------- the member


@router.get("/api/sharing")
def get_sharing(request: Request, db: Db) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    grants = db.scalars(
        select(ShareGrant)
        .where(ShareGrant.member_id == user.id, ShareGrant.status != "ended")
        .order_by(ShareGrant.created_at)
    ).all()
    connections = []
    for grant in grants:
        if grant.kind != "trainer":
            continue
        trainer = db.get(User, uuid.UUID(grant.grantee_id)) if grant.grantee_id else None
        connections.append(_grant_row(grant, trainer))
    return {
        "leadMode": LEAD_MODE,
        "consent": current_consent("trainer"),
        "leadConsent": current_consent("lead"),
        "defaults": TRAINER_DEFAULTS,
        "connections": connections,
        "leadOnly": [],
        "gyms": [],
        "nutrition": "not-linked",
    }


@router.post("/api/sharing/code")
def check_code(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    code = _lookup(db, request, user, body.get("code"))
    if isinstance(code, JSONResponse):
        return code
    if code.owner_id == user.id:
        return _fail(400, "that is your own code", "self")
    owner = db.get(User, code.owner_id)
    return {
        "kind": "trainer",
        "trainer": _person(owner),
        "gym": None,
        "leadMode": LEAD_MODE,
        "defaults": TRAINER_DEFAULTS,
        "leadDefaults": None,
        "consent": current_consent("trainer"),
        "expires": _ms(code.expires_at),
    }


@router.post("/api/sharing/connect")
def connect(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    if not consent_current("trainer", body.get("consent")):
        return _fail(
            409,
            "the consent text changed, please read it again",
            "consent-outdated",
            consent=current_consent("trainer"),
        )
    code = _lookup(db, request, user, body.get("code"))
    if isinstance(code, JSONResponse):
        return code
    if code.owner_id == user.id:
        return _fail(400, "that is your own code", "self")

    scopes = clean_scopes(body.get("scopes"))
    if shares_nothing(scopes):
        return _fail(400, "share at least one category", "nothing-shared")
    already = db.scalar(
        select(ShareGrant).where(
            ShareGrant.member_id == user.id,
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(code.owner_id),
            ShareGrant.status != "ended",
        )
    )
    if already is not None:
        return _fail(409, "you are already connected to this trainer", "already-connected", grantId=already.id)

    now = _now()
    grant = ShareGrant(
        id=new_id("gr_"),
        member_id=user.id,
        kind="trainer",
        grantee_id=str(code.owner_id),
        gym_id=code.gym_id,
        scopes=scopes,
        status="pending",
        created_at=now,
        updated_at=now,
    )
    db.add(grant)
    consent = ShareConsent(
        id=new_id("c_"),
        kind="trainer",
        member_id=user.id,
        subject_id=grant.id,
        v=current_consent("trainer")["v"],
        hash=current_consent("trainer")["hash"],
        lang=language_of(body.get("lang")),
        scopes=scopes,
        created_at=now,
        updated_at=now,
    )
    db.add(consent)
    grant.consent_id = consent.id
    code.uses += 1
    _append_log(
        db,
        user.id,
        "grant.create",
        actor=_self(user),
        grant_id=grant.id,
        peer=_peer_trainer(db.get(User, code.owner_id)),
    )
    db.commit()
    return {"ok": True, "id": grant.id, "status": grant.status, "leadId": None}


@router.post("/api/sharing/decline")
def decline_code(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    code = _find_code(db, body.get("code"))
    if code is not None:
        # Nothing is created and the code stays usable; the member's own log says they
        # said no, which is all anyone ever learns of it.
        _append_log(db, user.id, "invite.decline", actor=_self(user), peer=_peer_trainer(db.get(User, code.owner_id)))
        db.commit()
    return {"ok": True}


@router.post("/api/sharing/update")
def update_grant(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    if not consent_current("trainer", body.get("consent")):
        return _fail(
            409,
            "the consent text changed, please read it again",
            "consent-outdated",
            consent=current_consent("trainer"),
        )
    grant = db.get(ShareGrant, str(body.get("id") or ""))
    if grant is None or grant.member_id != user.id or grant.status == "ended":
        return _fail(404, "no such connection", "no-grant")
    if grant.kind == "lead":
        return _fail(400, "the gym lead sees what your trainer sees", "lead-mirrors")

    grant.scopes = clean_scopes(body.get("scopes"))
    grant.updated_at = _now()
    # A consent is never edited in place: the old one is revoked and a new one written,
    # so what was agreed to on a given day stays provable.
    old = db.get(ShareConsent, grant.consent_id) if grant.consent_id else None
    if old is not None and old.revoked_at is None:
        old.revoked_at = _now()
    consent = ShareConsent(
        id=new_id("c_"),
        kind="trainer",
        member_id=user.id,
        subject_id=grant.id,
        v=current_consent("trainer")["v"],
        hash=current_consent("trainer")["hash"],
        lang=language_of(body.get("lang")),
        scopes=grant.scopes,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(consent)
    grant.consent_id = consent.id
    _append_log(db, user.id, "grant.update", actor=_self(user), grant_id=grant.id)
    db.commit()
    return {"ok": True, "scopes": grant.scopes, "pairScopes": None}


@router.post("/api/sharing/disconnect")
def disconnect(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    grant = db.get(ShareGrant, str(body.get("id") or ""))
    if grant is None or grant.member_id != user.id or grant.status == "ended":
        return _fail(404, "no such connection", "no-grant")
    grant.status = "ended"
    grant.ended_by = "member"
    grant.ended_at = _now()
    grant.updated_at = _now()
    _append_log(
        db,
        user.id,
        "grant.end",
        actor=_self(user),
        grant_id=grant.id,
        peer=_peer_trainer(db.get(User, uuid.UUID(grant.grantee_id))),
    )
    db.commit()
    return {"ok": True}


@router.post("/api/sharing/leave")
def leave_gym(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    # Gyms are phase 4. Until a member can join one, there is nothing to leave.
    return _fail(404, "you are not in that gym", "not-member")


@router.get("/api/sharing/log")
def sharing_log(
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    before: Annotated[int | None, Query()] = None,
) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    statement = select(ShareLogEntry).where(ShareLogEntry.member_id == user.id)
    if before:
        statement = statement.where(ShareLogEntry.at < datetime.fromtimestamp(before / 1000, timezone.utc))
    rows = db.scalars(statement.order_by(ShareLogEntry.at.desc(), ShareLogEntry.created_at.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    return {
        "log": [_log_row(row) for row in page],
        "nextBefore": _ms(page[-1].at) if len(rows) > limit and page else None,
    }


@router.get("/api/sharing/export")
def sharing_export(request: Request, db: Db) -> Any:
    """Everything the server keeps about this member's sharing, in one file."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    grants = db.scalars(select(ShareGrant).where(ShareGrant.member_id == user.id)).all()
    consents = db.scalars(
        select(ShareConsent).where(ShareConsent.member_id == user.id).order_by(ShareConsent.created_at)
    ).all()
    log = db.scalars(
        select(ShareLogEntry).where(ShareLogEntry.member_id == user.id).order_by(ShareLogEntry.at)
    ).all()
    return {
        "exported": _ms(_now()),
        "server": str(request.base_url).rstrip("/"),
        "memberships": [],
        "grants": [
            {
                "id": g.id,
                "kind": g.kind,
                "granteeId": g.grantee_id,
                "gymId": g.gym_id,
                "scopes": g.scopes,
                "status": g.status,
                "consentId": g.consent_id,
                "created": _ms(g.created_at),
                "updated": _ms(g.updated_at),
                "endedBy": g.ended_by,
            }
            for g in grants
        ],
        "consents": [
            {
                "id": c.id,
                "kind": c.kind,
                "subjectId": c.subject_id,
                "v": c.v,
                "hash": c.hash,
                "lang": c.lang,
                "scopes": c.scopes,
                "at": _ms(c.created_at),
                "revokedAt": _ms(c.revoked_at),
            }
            for c in consents
        ],
        "log": [_log_row(row) for row in log],
        "inbox": [],
        "undo": [],
    }


# ---------------------------------------------------------------- the trainer


def _is_trainer(user: User) -> bool:
    return bool(user.is_trainer)


@router.get("/api/trainer")
def trainer_home(request: Request, db: Db) -> Any:
    """The trainer's own overview. Never any member data: that is the dashboard."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    if not _is_trainer(user):
        return _fail(403, "you cannot invite members here", "not-trainer")
    grants = db.scalars(
        select(ShareGrant).where(
            ShareGrant.kind == "trainer",
            ShareGrant.grantee_id == str(user.id),
            ShareGrant.status != "ended",
        )
    ).all()
    requests = []
    members = []
    for grant in grants:
        member = db.get(User, grant.member_id)
        if member is None or not member.is_active or member.deleted_at is not None:
            continue
        card = _person(member)
        if grant.status == "pending":
            requests.append(
                {"id": grant.id, "member": card, "gym": None, "scopes": grant.scopes, "created": _ms(grant.created_at)}
            )
        elif grant.status == "active":
            # Upstream asks its permission engine per category; here the grant is the
            # only source of scope, so the level is the one the member set.
            levels = {category_id: (grant.scopes or {}).get(category_id, "off") for category_id in CATEGORY_IDS}
            members.append(
                {
                    "grantId": grant.id,
                    "member": card,
                    "gym": None,
                    "scopes": grant.scopes,
                    "levels": levels,
                    "paused": _paused(grant, user),
                    "since": _ms(grant.created_at),
                }
            )
    codes = db.scalars(
        select(ShareCode)
        .where(
            ShareCode.owner_id == user.id,
            ShareCode.revoked_at.is_(None),
            ShareCode.expires_at > _now(),
            ShareCode.uses < ShareCode.max_uses,
        )
        .order_by(ShareCode.created_at.desc())
    ).all()
    return {
        "canInviteFree": True,
        "gyms": [],
        "codes": [
            {"id": c.id, "gymId": c.gym_id, "uses": c.uses, "maxUses": c.max_uses, "expires": _ms(c.expires_at)}
            for c in codes
        ],
        "requests": requests,
        "members": members,
    }


@router.post("/api/trainer/codes")
def create_code(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """The code is shown once, here. ``link`` opens the member's page with it filled in."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    if not _is_trainer(user):
        return _fail(403, "you cannot invite members here", "not-trainer")
    body = body or {}
    if body.get("gymId"):
        # A studio code needs a role in that gym, which arrives with gyms (phase 4).
        return _fail(403, "you cannot invite members here", "not-in-gym")
    code = make_code("TR")
    normalized = normalize_code(code)
    assert normalized
    max_uses = max(1, min(CODE_MAX_USES, int(body.get("maxUses") or 1)))
    days = max(1, min(30, int(body.get("days") or CODE_DAYS)))
    row = ShareCode(
        id=new_id("k_"),
        code_hash=code_hash(normalized),
        kind="trainer",
        owner_id=user.id,
        gym_id=None,
        uses=0,
        max_uses=max_uses,
        expires_at=_now() + timedelta(days=days),
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(row)
    db.commit()
    origin = str(request.base_url).rstrip("/")
    return {
        "id": row.id,
        "code": code,
        "link": f"{origin}/#/settings/trainer?code={code}",
        "expires": _ms(row.expires_at),
        "maxUses": row.max_uses,
        "gymId": None,
    }


@router.post("/api/trainer/codes/revoke")
def revoke_code(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    row = db.get(ShareCode, str(body.get("id") or ""))
    if row is None or row.owner_id != user.id:
        return _fail(404, "no such code", "no-code")
    row.revoked_at = row.revoked_at or _now()
    db.commit()
    return {"ok": True}


@router.post("/api/trainer/requests/answer")
def answer_request(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    grant = db.get(ShareGrant, str(body.get("id") or ""))
    if (
        grant is None
        or grant.kind != "trainer"
        or grant.grantee_id != str(user.id)
        or grant.status != "pending"
    ):
        return _fail(404, "no such request", "no-request")
    accepted = body.get("accept") is True
    grant.updated_at = _now()
    if accepted:
        grant.status = "active"
    else:
        grant.status = "ended"
        grant.ended_by = "trainer"
        grant.ended_at = _now()
    _append_log(
        db,
        grant.member_id,
        "grant.accept" if accepted else "grant.decline",
        actor=_peer_trainer(user),
        grant_id=grant.id,
    )
    db.commit()
    return {"ok": True, "status": grant.status}


@router.post("/api/trainer/disconnect")
def trainer_disconnect(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    grant = db.get(ShareGrant, str(body.get("id") or ""))
    if grant is None or grant.kind != "trainer" or grant.grantee_id != str(user.id) or grant.status == "ended":
        return _fail(404, "no such member", "no-grant")
    grant.status = "ended"
    grant.ended_by = "trainer"
    grant.ended_at = _now()
    grant.updated_at = _now()
    _append_log(db, grant.member_id, "grant.end", actor=_peer_trainer(user), grant_id=grant.id)
    db.commit()
    return {"ok": True}


@router.post("/api/admin/users/trainer")
def appoint_trainer(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """Make or unmake a trainer. openGym's admin does this, so an admin does it here.

    Taking it away pauses that trainer's members at once, because a grant is only
    live while the trainer may still train (``_paused``).
    """

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    if not (user.is_admin or user.is_owner):
        return _fail(403, "only an admin can do that", "forbidden")
    body = body or {}
    target = db.scalar(select(User).where(User.username == str(body.get("username") or "")))
    if target is None:
        return _fail(404, "no such user", "no-user")
    target.is_trainer = body.get("free") is True
    db.commit()
    return {"ok": True, "free": target.is_trainer}


UNDO_DAYS = 30


@router.get("/api/sharing/changes")
def sharing_changes(
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Any:
    """What trainers changed in this member's training, newest first, and what can still be undone."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    rows = db.scalars(
        select(ShareChange).where(ShareChange.member_id == user.id).order_by(ShareChange.at.desc()).limit(limit)
    ).all()
    cutoff = utcnow() - timedelta(days=UNDO_DAYS)
    return {
        "changes": [
            {
                "id": row.id,
                "at": _ms(row.at),
                "by": row.by,
                "accepted": bool(row.accepted),
                "cats": row.cats or [],
                "summary": row.summary or [],
                "undoneAt": _ms(row.undone_at),
                "canUndo": row.undone_at is None and row.at >= cutoff,
            }
            for row in rows
        ]
    }


@router.post("/api/sharing/undo")
def sharing_undo(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """Undo one change a trainer made, as the member's own newest edit.

    When the member changed the same entry since, it asks first: 409 ``changed-since``, then
    the same call with ``force``. The undo is written with the client's own stamps, so it
    wins on every device rather than fighting the trainer's change.
    """

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    row = db.get(ShareChange, str(body.get("id") or ""))
    if row is None or row.member_id != user.id:
        return _fail(404, "nothing to undo there", "no-undo")
    if row.undone_at is not None:
        return _fail(409, "already undone", "already-undone")
    if row.at < utcnow() - timedelta(days=UNDO_DAYS):
        return _fail(410, "too old to undo", "too-old")

    now_ms = int(utcnow().timestamp() * 1000)
    outcome: dict[str, Any] = {}

    def mutate(state: dict[str, Any]) -> None:
        now = fingerprint_of(state, row.touched or [])
        moved = [key for key, value in (row.fp or {}).items() if now.get(key) != value]
        if moved and body.get("force") is not True:
            outcome["moved"] = moved
            return
        apply_restores(state, row.inverse or [], t=now_ms)

    # The document is written in the same transaction as the marker that says it was undone.
    from app.modules.sharing.dashboard import write_state

    write_state(db, user.id, mutate)
    if outcome.get("moved"):
        db.rollback()
        return _fail(409, "you changed it since; undo anyway?", "changed-since", moved=outcome["moved"])
    row.undone_at = utcnow()
    _append_log(
        db,
        user.id,
        "trainer.undo",
        actor={"kind": "self", "id": str(user.id), "name": user.username},
        peer=row.by,
        msg=", ".join(str(one.get("kind")) for one in (row.summary or []))[:200],
    )
    db.commit()
    return {"ok": True}


def _inbox_row(item: ShareInbox) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": item.id,
        "at": _ms(item.at),
        "kind": item.kind,
        "status": item.status,
        "seen": bool(item.seen),
    }
    for key, value in (
        ("from", item.by),
        ("grantId", item.grant_id),
        ("summary", item.summary),
        ("cats", item.cats),
        ("message", item.message),
        ("text", item.text),
        ("about", item.about),
        ("workoutId", item.workout_id),
        ("workout", item.workout),
        ("answeredAt", _ms(item.answered_at)),
    ):
        if value:
            row[key] = value
    # A suggestion's operations are not handed back: what it would do is in `summary`, and the
    # proposal is the server's to keep until the member answers it.
    return row


@router.get("/api/sharing/inbox")
def sharing_inbox(request: Request, db: Db, limit: Annotated[int, Query(ge=1, le=200)] = 100) -> Any:
    """The member's inbox: suggestions, comments and notices, newest first, with what can be undone."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    items = db.scalars(
        select(ShareInbox).where(ShareInbox.member_id == user.id).order_by(ShareInbox.at.desc()).limit(limit)
    ).all()
    cutoff = utcnow() - timedelta(days=UNDO_DAYS)
    changes = db.scalars(
        select(ShareChange).where(ShareChange.member_id == user.id).order_by(ShareChange.at.desc()).limit(50)
    ).all()
    return {
        "items": [_inbox_row(item) for item in items],
        "undo": [
            {
                "id": row.id,
                "at": _ms(row.at),
                "by": row.by,
                "accepted": bool(row.accepted),
                "cats": row.cats or [],
                "summary": row.summary or [],
                "undoneAt": _ms(row.undone_at),
                "canUndo": row.undone_at is None and row.at >= cutoff,
            }
            for row in changes
        ],
        "unseen": sum(1 for item in items if not item.seen and item.status == "open"),
    }


@router.post("/api/sharing/inbox/seen")
def sharing_inbox_seen(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """Marks items as seen: the ones named, or every unseen one."""

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    wanted = {str(one) for one in body.get("ids") or []} if isinstance(body.get("ids"), list) else None
    rows = db.scalars(select(ShareInbox).where(ShareInbox.member_id == user.id, ShareInbox.seen.is_(False))).all()
    hit = 0
    for item in rows:
        if wanted is not None and item.id not in wanted:
            continue
        item.seen = True
        hit += 1
    db.commit()
    return {"ok": True, "seen": hit}


@router.post("/api/sharing/inbox/answer")
def sharing_inbox_answer(request: Request, db: Db, body: dict[str, Any] | None = None) -> Any:
    """Takes or leaves a suggestion; marks a comment or a notice as read.

    Accepting applies exactly the operations the trainer proposed, checked again against the
    connection as it stands now: a suggestion whose connection has ended, or whose level has
    been lowered since, is expired rather than applied.
    """

    user = _require(request, db)
    if isinstance(user, JSONResponse):
        return user
    body = body or {}
    item = db.get(ShareInbox, str(body.get("id") or ""))
    if item is None or item.member_id != user.id:
        return _fail(404, "nothing like that in your inbox", "no-item")

    if item.kind in ("notice", "comment"):
        item.status = "read"
        item.seen = True
        item.answered_at = utcnow()
        db.commit()
        return {"ok": True, "status": "read"}

    if item.kind != "suggest":
        return _fail(400, "cannot answer that", "kind")
    if item.status != "open":
        return _fail(410, "that one is not open any more", "not-open", was=item.status)

    grant = db.get(ShareGrant, item.grant_id) if item.grant_id else None
    if grant is None:
        grant = db.scalar(
            select(ShareGrant).where(
                ShareGrant.member_id == user.id,
                ShareGrant.kind == "trainer",
                ShareGrant.grantee_id == str((item.by or {}).get("id")),
                ShareGrant.status == "active",
            )
        )
    trainer = db.get(User, uuid.UUID(str((item.by or {}).get("id")))) if (item.by or {}).get("id") else None
    if grant is None or grant.status != "active" or _paused(grant, trainer):
        item.status = "expired"
        item.answered_at = utcnow()
        db.commit()
        return _fail(410, "that connection ended, so the suggestion did too", "expired")

    if body.get("accept") is not True:
        item.status = "declined"
        item.seen = True
        item.answered_at = utcnow()
        _append_log(db, user.id, "suggest.decline", actor={"kind": "self", "id": str(user.id), "name": user.username}, peer=item.by)
        db.commit()
        return {"ok": True, "status": "declined"}

    # The member saying yes is what lets the change through, not the level they granted: a
    # suggestion exists exactly because the level was "suggest". What still has to hold is
    # that the category is shared at all, since they may have turned it off since.
    levels = clean_scopes(grant.scopes)
    ops = [op for op in (item.ops or []) if rank(levels.get(OP_CATEGORY.get(op.get("op"), ""), "off")) > 0]
    if not ops:
        item.status = "expired"
        item.answered_at = utcnow()
        db.commit()
        return _fail(410, "you lowered what they may change, so that suggestion no longer applies", "level")

    now_ms = int(utcnow().timestamp() * 1000)
    by = item.by or {}
    written: dict[str, Any] = {}

    def mutate(state: dict[str, Any]) -> None:
        records = apply_ops(state, ops, by=by, t=now_ms)
        written["records"] = records
        written["fp"] = fingerprint_of(state, [one for record in records for one in record["touched"]])

    from app.modules.sharing.dashboard import write_state

    write_state(db, user.id, mutate)
    records = written.get("records") or []
    cats = sorted({record["cat"] for record in records})
    change = ShareChange(
        id=new_id("ch_"),
        member_id=user.id,
        at=utcnow(),
        by=by,
        grant_id=grant.id,
        accepted=True,
        cats=cats,
        summary=[record["summary"] for record in records],
        inverse=[one for record in records for one in record["inverse"]],
        touched=[one for record in records for one in record["touched"]],
        fp=written.get("fp") or {},
    )
    db.add(change)
    item.status = "accepted"
    item.seen = True
    item.answered_at = utcnow()
    _append_log(
        db,
        user.id,
        "suggest.accept",
        actor={"kind": "self", "id": str(user.id), "name": user.username},
        peer=by,
        cat=cats[0] if cats else None,
        msg=", ".join(str(one.get("kind")) for one in change.summary or [])[:200],
    )
    db.commit()
    return {"ok": True, "status": "accepted", "changeId": change.id}


__all__ = ["router", "SESSION_COOKIE"]
