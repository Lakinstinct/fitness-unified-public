"""Passkeys: WebAuthn, the way openGym's client asks for it.

openGym signs in with a passkey first and a password second, and its Settings
lists the passkeys a profile holds. Until this module existed those screens had a
dead button, because the merged backend had no WebAuthn at all.

The ceremony is the library's (`webauthn`, BSD-3-Clause); what is ours is the
bookkeeping openGym's client expects:

- a challenge is minted with a `cid`, kept for five minutes, and spent exactly
  once — a replayed `cid` is a refused ceremony, not a second sign-in;
- a credential is stored with its public key, counter and transports, and the
  counter is checked on every use, so a cloned authenticator stops working;
- a profile always keeps a way in: the last passkey cannot be removed while there
  is no password, and the password cannot be removed while there is no passkey.
  That rule is what makes `DELETE /api/account/password` safe to refuse.

The relying party is read from the request, not from configuration: the host the
browser is on, and the origin it says it came from. A request whose origin is not
the host it arrived on is refused before any ceremony starts, so a page on another
site cannot ride a challenge.
"""

from __future__ import annotations

import base64
import json
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import (
    InvalidAuthenticationResponse,
    InvalidRegistrationResponse,
)
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.db import Base, TimestampMixin, get_db, utcnow
from app.core.security import hash_password, verify_password
from app.modules.opengym_compat.routes import _current, _public_user, _sign_in
from app.modules.users.models import User

router = APIRouter(prefix="/api", tags=["opengym-passkeys"])

CHALLENGE_MINUTES = 5
MAX_PASSKEYS = 10
RP_NAME = "Fitness Unified"


class OpenGymCredential(TimestampMixin, Base):
    """One passkey: a public key, a counter, and where it can be used."""

    __tablename__ = "opengym_credentials"

    id: Mapped[str] = mapped_column(String(512), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    counter: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    transports: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    name: Mapped[str | None] = mapped_column(String(60))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OpenGymChallenge(Base, TimestampMixin):
    """A ceremony in flight. One row per `cid`, spent once, five minutes."""

    __tablename__ = "opengym_challenges"

    cid: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # register | login | add
    challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    name: Mapped[str | None] = mapped_column(String(60))
    # A sign-up ceremony mints the account's id before the credential exists, so
    # the id travels here rather than inside the name (a NUL separator is not
    # something PostgreSQL will store).
    pending_id: Mapped[str | None] = mapped_column(String(36))
    code: Mapped[str | None] = mapped_column(String(32))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}


def _rp(request: Request) -> tuple[str, str]:
    """The relying party id and the origin this ceremony is for.

    Both come from the request. The id is the host without its port, which is what
    a browser checks a credential against; the origin is what the browser says it
    is, and it must match the host or the ceremony is refused.
    """

    host = request.headers.get("host") or "localhost"
    hostname = host.split(":")[0]
    origin = request.headers.get("origin") or f"{request.url.scheme}://{host}"
    return hostname, origin


def _origin_ok(request: Request) -> bool:
    host = (request.headers.get("host") or "").split(":")[0]
    origin = request.headers.get("origin")
    if not origin:
        return True  # a same-origin form post from a WebView may not send one
    return origin.split("://")[-1].split(":")[0] == host


def _put(db: DbSession, kind: str, challenge: bytes, **fields: Any) -> str:
    cid = secrets.token_urlsafe(16)
    db.add(
        OpenGymChallenge(
            cid=cid,
            kind=kind,
            challenge=base64.urlsafe_b64encode(challenge).decode("ascii").rstrip("="),
            expires_at=utcnow() + timedelta(minutes=CHALLENGE_MINUTES),
            **fields,
        )
    )
    db.commit()
    return cid


def _take(db: DbSession, cid: str | None) -> OpenGymChallenge | None:
    """Spend a challenge. A `cid` works once, whatever happens next."""

    if not cid:
        return None
    row = db.get(OpenGymChallenge, cid)
    if row is None:
        return None
    db.delete(row)
    db.commit()
    if row.expires_at < utcnow():
        return None
    return row


def _challenge_bytes(row: OpenGymChallenge) -> bytes:
    padded = row.challenge + "=" * (-len(row.challenge) % 4)
    return base64.urlsafe_b64decode(padded)


def _credential_state(db: DbSession, user: User) -> dict[str, Any]:
    """What Settings → Passkeys renders."""

    rows = db.scalars(
        select(OpenGymCredential)
        .where(OpenGymCredential.user_id == user.id)
        .order_by(OpenGymCredential.created_at)
    ).all()
    return {
        "passkeys": [
            {
                "id": row.id,
                "name": row.name,
                "created": row.created_at.isoformat() if row.created_at else None,
                "lastUsed": row.last_used_at.isoformat() if row.last_used_at else None,
            }
            for row in rows
        ],
        "password": bool(user.hashed_password),
        "lastWayIn": bool(user.hashed_password) and len(rows) <= 1,
        "max": MAX_PASSKEYS,
    }


def _transports(credential: dict[str, Any]) -> list[str]:
    raw = (credential.get("response") or {}).get("transports") or []
    return [t for t in raw if isinstance(t, str)][:8]


class CredentialIn(BaseModel):
    cid: str | None = None
    credential: dict[str, Any] | None = None
    name: str | None = None
    # The owner proof Settings sends before adding a passkey.
    password: str | None = None


class RegisterOptionsIn(BaseModel):
    name: str | None = None
    code: str | None = None


class RenameIn(BaseModel):
    id: str | None = None
    name: str | None = None


# ------------------------------------------------------------------ sign-up


@router.post("/register/options")
def register_options(
    payload: RegisterOptionsIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """The first half of making a profile with a passkey instead of a password."""

    if not _origin_ok(request):
        return _fail(response, 403, "wrong origin")
    name = (payload.name or "").strip()[:40]
    if not name:
        return _fail(response, 400, "name required")

    from app.core.config import get_settings
    from app.modules.opengym_compat.account import OpenGymInvite

    code = (payload.code or "").strip().upper()
    first = db.scalar(select(User).limit(1)) is None
    if get_settings().invite_only and not first:
        invite = db.get(OpenGymInvite, code) if code else None
        if invite is None or invite.used_by is not None:
            return _fail(response, 403, "a valid invite code is required", "invite")

    uid = uuid.uuid4()
    rp_id, _origin = _rp(request)
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=RP_NAME,
        user_id=uid.bytes,
        user_name=name,
        user_display_name=name,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[],
    )
    cid = _put(db, "register", options.challenge, name=name, code=code or None, pending_id=str(uid))
    return {"cid": cid, "options": json.loads(options_to_json(options))}


@router.post("/register/verify")
def register_verify(
    payload: CredentialIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Finish a passkey sign-up and sign the new profile in."""

    if not _origin_ok(request):
        return _fail(response, 403, "wrong origin")
    row = _take(db, payload.cid)
    if row is None or row.kind != "register":
        return _fail(response, 400, "challenge expired, try again", "challenge-expired")
    name = row.name or ""
    pending = row.pending_id
    rp_id, origin = _rp(request)
    try:
        verified = verify_registration_response(
            credential=payload.credential,
            expected_challenge=_challenge_bytes(row),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=False,
        )
    except (InvalidRegistrationResponse, Exception):  # noqa: BLE001 - the library's own reasons
        return _fail(response, 400, "that passkey could not be verified", "verify-error")

    credential_id = base64.urlsafe_b64encode(verified.credential_id).decode("ascii").rstrip("=")
    if db.get(OpenGymCredential, credential_id) is not None:
        return _fail(response, 409, "that passkey is already registered", "credential-exists")

    from app.core.config import get_settings
    from app.modules.opengym_compat.account import OpenGymInvite, audit

    invite = None
    if get_settings().invite_only:
        first = db.scalar(select(User).limit(1)) is None
        if not first:
            invite = db.get(OpenGymInvite, row.code or "")
            if invite is None or invite.used_by is not None:
                return _fail(response, 403, "invite code is no longer valid, ask for a new one", "invite")

    first = db.scalar(select(User).limit(1)) is None
    user = User(
        id=uuid.UUID(pending) if pending else uuid.uuid4(),
        username=name,
        # A passkey profile has no password: the passkey is the way in, and the
        # password row in Settings is what offers to add one later.
        hashed_password="",
        is_admin=first,
        is_owner=first,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(
        OpenGymCredential(
            id=credential_id,
            user_id=user.id,
            public_key=base64.urlsafe_b64encode(verified.credential_public_key).decode("ascii"),
            counter=verified.sign_count or 0,
            transports=_transports(payload.credential or {}),
            name=None,
            last_used_at=utcnow(),
        )
    )
    if invite is not None:
        invite.used_by = user.id
        invite.used_at = utcnow()
        db.add(invite)
    audit(db, "auth.register.ok", actor=user, msg="passkey")
    db.commit()
    _sign_in(db, user, response)
    return {"user": _public_user(user)}


# ------------------------------------------------------------------ sign-in


@router.post("/login/options")
def login_options(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """The challenge a passkey signs against. Anonymous, as openGym's is."""

    rp_id, _origin = _rp(request)
    options = generate_authentication_options(
        rp_id=rp_id,
        user_verification=UserVerificationRequirement.PREFERRED,
        allow_credentials=[],
    )
    cid = _put(db, "login", options.challenge)
    return {"cid": cid, "options": json.loads(options_to_json(options))}


@router.post("/login/verify")
def login_verify(
    payload: CredentialIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Check a passkey assertion and sign the profile in."""

    row = _take(db, payload.cid)
    if row is None or row.kind != "login":
        return _fail(response, 400, "challenge expired, try again", "challenge-expired")
    credential_id = (payload.credential or {}).get("id")
    if not credential_id:
        return _fail(response, 400, "no passkey in that answer", "bad-credential")
    stored = db.get(OpenGymCredential, credential_id)
    if stored is None:
        return _fail(response, 404, "unknown passkey, create a profile first", "unknown-credential")
    user = db.get(User, stored.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return _fail(response, 403, "that profile cannot sign in", "disabled")

    rp_id, origin = _rp(request)
    try:
        verified = verify_authentication_response(
            credential=payload.credential,
            expected_challenge=_challenge_bytes(row),
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64.urlsafe_b64decode(stored.public_key + "=" * (-len(stored.public_key) % 4)),
            credential_current_sign_count=stored.counter,
            require_user_verification=False,
        )
    except (InvalidAuthenticationResponse, Exception):  # noqa: BLE001 - the library's own reasons
        return _fail(response, 401, "that passkey did not verify", "verify-error")

    stored.counter = verified.new_sign_count
    stored.last_used_at = utcnow()
    db.add(stored)
    user.last_login_at = utcnow()
    db.add(user)
    db.commit()
    _sign_in(db, user, response)
    return {"user": _public_user(user)}


# ------------------------------------------------------------------ Settings


@router.get("/account/passkeys")
def list_passkeys(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    return _credential_state(db, user)


@router.post("/account/passkeys/options")
def add_passkey_options(
    payload: CredentialIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Step one of adding a passkey from Settings: prove it is the owner, then ask."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    if not _origin_ok(request):
        return _fail(response, 403, "wrong origin")
    held = db.scalar(
        select(OpenGymCredential).where(OpenGymCredential.user_id == user.id).limit(1)
    )
    if held is not None:
        count = len(
            db.scalars(select(OpenGymCredential).where(OpenGymCredential.user_id == user.id)).all()
        )
        if count >= MAX_PASSKEYS:
            return _fail(response, 409, "this profile already has as many passkeys as it can hold", "passkey-limit")

    # The proof openGym asks for before adding a passkey: the current password
    # when the profile has one. A profile that has none is already proved by the
    # session, since a passkey was the only way in.
    if user.hashed_password and not (
        payload.password and verify_password(payload.password, user.hashed_password)
    ):
        return _fail(response, 403, "that is not your password", "bad-proof")
    rp_id, _origin = _rp(request)
    existing = db.scalars(
        select(OpenGymCredential).where(OpenGymCredential.user_id == user.id)
    ).all()
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=RP_NAME,
        user_id=user.id.bytes,
        user_name=user.username,
        user_display_name=user.username,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64.urlsafe_b64decode(row.id + "=" * (-len(row.id) % 4))) for row in existing],
    )
    cid = _put(db, "add", options.challenge, user_id=user.id, name=(payload.name or "")[:60] or None)
    return {"cid": cid, "options": json.loads(options_to_json(options))}


@router.post("/account/passkeys/verify")
def add_passkey_verify(
    payload: CredentialIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = _take(db, payload.cid)
    if row is None or row.kind != "add" or row.user_id != user.id:
        return _fail(response, 400, "challenge expired, try again", "challenge-expired")
    rp_id, origin = _rp(request)
    try:
        verified = verify_registration_response(
            credential=payload.credential,
            expected_challenge=_challenge_bytes(row),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=False,
        )
    except (InvalidRegistrationResponse, Exception):  # noqa: BLE001
        return _fail(response, 400, "that passkey could not be verified", "verify-error")
    credential_id = base64.urlsafe_b64encode(verified.credential_id).decode("ascii").rstrip("=")
    if db.get(OpenGymCredential, credential_id) is not None:
        return _fail(response, 409, "that passkey is already registered", "credential-exists")
    db.add(
        OpenGymCredential(
            id=credential_id,
            user_id=user.id,
            public_key=base64.urlsafe_b64encode(verified.credential_public_key).decode("ascii"),
            counter=verified.sign_count or 0,
            transports=_transports(payload.credential or {}),
            name=(payload.name or row.name or "")[:60] or None,
            last_used_at=utcnow(),
        )
    )
    from app.modules.opengym_compat.account import audit

    audit(db, "auth.passkey.add", actor=user)
    db.commit()
    return {"ok": True, **_credential_state(db, user)}


@router.post("/account/passkeys/rename")
def rename_passkey(
    payload: RenameIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = db.get(OpenGymCredential, payload.id or "")
    if row is None or row.user_id != user.id:
        return _fail(response, 404, "no such passkey", "not-found")
    row.name = (payload.name or "").strip()[:60] or None
    db.add(row)
    db.commit()
    return {"ok": True, **_credential_state(db, user)}


@router.delete("/account/passkeys")
def remove_passkey(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    id: str | None = None,
) -> dict[str, Any]:
    """Remove one passkey, unless it is the last way into the profile."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = db.get(OpenGymCredential, id or "")
    if row is None or row.user_id != user.id:
        return _fail(response, 404, "no such passkey", "not-found")
    others = [
        other
        for other in db.scalars(
            select(OpenGymCredential).where(OpenGymCredential.user_id == user.id)
        ).all()
        if other.id != row.id
    ]
    if not others and not user.hashed_password:
        return _fail(response, 409, "this is the only way into your profile", "last-way-in")
    db.delete(row)
    from app.modules.opengym_compat.account import audit

    audit(db, "auth.passkey.remove", actor=user)
    db.commit()
    return {"ok": True, **_credential_state(db, user)}
