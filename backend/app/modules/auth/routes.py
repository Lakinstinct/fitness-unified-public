"""Sign-in, token exchange, refresh and API keys.

The contract is Endurain's, kept deliberately:

* ``POST /auth/login`` is form-encoded and needs ``X-Client-Type``.
* A web client gets the access token in the body and the refresh token in an
  httpOnly ``SameSite=Strict`` cookie; the two cookie routes check ``Origin``.
* A mobile client sends ``code_challenge``/``code_challenge_method=S256`` and
  gets ``next_step: exchange`` with a session id, which it redeems at
  ``POST /auth/sessions/{id}/tokens`` with its ``code_verifier``.
* ``X-Device-Id`` is accepted and minted when absent.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Cookie, Depends, Form, Header, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.deps import AuthError, CurrentUser, check_origin
from app.core.security import (
    create_token,
    hash_password,
    hash_secret,
    new_api_key,
    new_device_id,
    pkce_matches,
    verify_password,
)
from app.modules.auth.models import ApiKey, Device, Session as AuthSession
from app.modules.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "fu_refresh_token"
DEVICE_COOKIE = "fu_device"


class UserOut(BaseModel):
    id: str
    username: str
    email: str | None
    is_admin: bool
    weight_unit: str
    week_start: str
    locale: str


def user_out(user: User) -> UserOut:
    return UserOut(
        id=str(user.id),
        username=user.username,
        email=user.email,
        is_admin=user.is_admin,
        weight_unit=user.weight_unit,
        week_start=user.week_start,
        locale=user.locale,
    )


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=200)


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(payload: RegisterIn, db: Annotated[DbSession, Depends(get_db)]) -> UserOut:
    """Create an account."""

    exists = db.scalar(select(User).where(User.username == payload.username))
    if exists is not None:
        raise AuthError("username-taken")
    user = User(
        username=payload.username,
        email=str(payload.email) if payload.email else None,
        hashed_password=hash_password(payload.password),
        # The first account on a fresh server is the administrator.
        is_admin=db.scalar(select(User).limit(1)) is None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user_out(user)


def _resolve_device(
    db: DbSession, user: User, device_id: str | None
) -> Device:
    """Find or mint the device row for this sign-in."""

    if device_id:
        device = db.scalar(
            select(Device).where(Device.user_id == user.id, Device.device_id == device_id)
        )
        if device is not None:
            device.last_seen_at = utcnow()
            db.add(device)
            return device
    device = Device(user_id=user.id, device_id=device_id or new_device_id(), last_seen_at=utcnow())
    db.add(device)
    db.flush()
    return device


def _issue_tokens(
    db: DbSession,
    session: AuthSession,
    user: User,
    response: Response,
    client_type: str,
) -> dict[str, Any]:
    """Mint an access and a refresh token for a session."""

    settings = get_settings()
    access = create_token(
        kind="access",
        subject=str(user.id),
        session_id=str(session.id),
        client_type=client_type,
        expires_in=timedelta(minutes=settings.access_token_minutes),
    )
    refresh = create_token(
        kind="refresh",
        subject=str(user.id),
        session_id=str(session.id),
        client_type=client_type,
        expires_in=timedelta(days=settings.refresh_token_days),
    )
    now = utcnow()
    session.refresh_token_hash = hash_secret(refresh)
    session.state = "active"
    session.last_refresh_at = now
    session.idle_expires_at = now + timedelta(hours=settings.session_idle_hours)
    if session.absolute_expires_at is None:
        session.absolute_expires_at = now + timedelta(hours=settings.session_absolute_hours)
    db.add(session)
    db.commit()

    body: dict[str, Any] = {
        "next_step": "tokens",
        "session_id": str(session.id),
        "access_token": access,
        "expires_in": settings.access_token_minutes * 60,
        "refresh_token_expires_in": settings.refresh_token_days * 86400,
        "token_type": "bearer",
    }

    if client_type == "web":
        response.set_cookie(
            REFRESH_COOKIE,
            refresh,
            max_age=settings.refresh_token_days * 86400,
            httponly=True,
            samesite="strict",
            path="/",
        )
    else:
        body["refresh_token"] = refresh
    body["device_id"] = session.device_id and None
    return body


@router.post("/login")
def login(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    client_type: Annotated[str, Header(alias="X-Client-Type")],
    code_challenge: Annotated[str | None, Form()] = None,
    code_challenge_method: Annotated[str | None, Form()] = None,
    device_id_header: Annotated[str | None, Header(alias="X-Device-Id")] = None,
) -> dict[str, Any]:
    """Sign in with a name or an e-mail address, and a password.

    Endurain's accounts are identified by e-mail and openGym's by name, so the
    merged sign-in takes either in the same field: an account that has an address
    can sign in with it, and one that does not still signs in with its name.
    """

    if client_type not in ("web", "mobile"):
        raise AuthError("invalid-client-type")

    if client_type == "mobile":
        if not code_challenge or code_challenge_method != "S256":
            raise AuthError("invalid-pkce")
    elif code_challenge is not None:
        raise AuthError("invalid-pkce")

    wanted = (username or "").strip()
    user = db.scalar(
        select(User).where(
            (User.username == wanted)
            | (func.lower(User.email) == wanted.lower() if wanted else False)
        )
    )
    if user is None or not verify_password(password, user.hashed_password) or not user.is_active:
        raise AuthError("invalid-credentials", scheme="Session")

    user.last_login_at = utcnow()
    device = _resolve_device(db, user, device_id_header)

    session = AuthSession(
        user_id=user.id,
        client_type=client_type,
        state="pending" if client_type == "mobile" else "active",
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        device_id=device.id,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    if client_type == "mobile":
        return {
            "next_step": "exchange",
            "session_id": str(session.id),
            "device_id": device.device_id,
        }

    body = _issue_tokens(db, session, user, response, "web")
    response.set_cookie(
        DEVICE_COOKIE,
        device.device_id,
        max_age=400 * 86400,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return body


class ExchangeIn(BaseModel):
    code_verifier: str = Field(min_length=43, max_length=128)


@router.post("/sessions/{session_id}/tokens")
def exchange_session(
    session_id: uuid.UUID,
    payload: ExchangeIn,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    client_type: Annotated[str, Header(alias="X-Client-Type")],
) -> dict[str, Any]:
    """Redeem a mobile session for tokens with the PKCE verifier."""

    if client_type != "mobile":
        raise AuthError("invalid-client-type")

    session = db.get(AuthSession, session_id)
    if session is None or session.state != "pending" or session.client_type != "mobile":
        raise AuthError("session-ended", scheme="Session")
    if not pkce_matches(payload.code_verifier, session.code_challenge or ""):
        raise AuthError("invalid-pkce", scheme="Session")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AuthError("session-ended", scheme="Session")
    return _issue_tokens(db, session, user, response, "mobile")


class RefreshIn(BaseModel):
    refresh_token: str | None = None


@router.post("/refresh")
def refresh(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    client_type: Annotated[str, Header(alias="X-Client-Type")],
    payload: RefreshIn | None = None,
    cookie_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> dict[str, Any]:
    """Rotate a refresh token into a new token pair."""

    if client_type not in ("web", "mobile"):
        raise AuthError("invalid-client-type")

    if client_type == "web":
        check_origin(request)
        token = cookie_token
    else:
        token = payload.refresh_token if payload else None

    if not token:
        raise AuthError("session-ended", scheme="Session")

    from app.core.security import decode_token
    import jwt

    try:
        claims = decode_token(token, kind="refresh")
    except jwt.PyJWTError as exc:
        raise AuthError("session-ended", scheme="Session") from exc

    session = db.get(AuthSession, uuid.UUID(claims["sid"]))
    if session is None or session.ended_at is not None:
        raise AuthError("session-ended", scheme="Session")
    if session.client_type != client_type:
        raise AuthError("session-ended", scheme="Session")

    presented = hash_secret(token)
    if session.refresh_token_hash != presented:
        # A token that was already rotated has been replayed: end the session.
        session.ended_at = utcnow()
        session.state = "ended"
        db.add(session)
        db.commit()
        raise AuthError("session-ended", scheme="Session")

    now = utcnow()
    if session.absolute_expires_at and session.absolute_expires_at < now:
        raise AuthError("session-ended", scheme="Session")
    if session.idle_expires_at and session.idle_expires_at < now:
        raise AuthError("session-ended", scheme="Session")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AuthError("session-ended", scheme="Session")

    session.rotated_from_hash = presented
    body = _issue_tokens(db, session, user, response, client_type)
    if client_type == "mobile":
        device = db.get(Device, session.device_id) if session.device_id else None
        body["device_id"] = device.device_id if device else None
    return body


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    client_type: Annotated[str, Header(alias="X-Client-Type")],
    cookie_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> Response:
    """End the current session."""

    if client_type == "web":
        check_origin(request)

    if cookie_token:
        from app.core.security import decode_token
        import jwt

        try:
            claims = decode_token(cookie_token, kind="refresh")
            session = db.get(AuthSession, uuid.UUID(claims["sid"]))
            if session is not None:
                session.ended_at = utcnow()
                session.state = "ended"
                db.add(session)
                db.commit()
        except jwt.PyJWTError:
            pass

    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    """Return the signed-in account."""

    return user_out(user)


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["read", "write"])


class ApiKeyOut(BaseModel):
    id: str
    name: str
    prefix: str
    scopes: list[str]
    created_at: str


class ApiKeyCreated(ApiKeyOut):
    key: str


@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_api_keys(user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]) -> list[ApiKeyOut]:
    """List the caller's API keys, never their secrets."""

    rows = db.scalars(
        select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
    ).all()
    return [
        ApiKeyOut(
            id=str(row.id),
            name=row.name,
            prefix=row.prefix,
            scopes=row.scopes,
            created_at=row.created_at.isoformat(),
        )
        for row in rows
    ]


@router.post("/api-keys", status_code=status.HTTP_201_CREATED, response_model=ApiKeyCreated)
def create_api_key(
    payload: ApiKeyIn, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> ApiKeyCreated:
    """Mint a scoped API key. The secret is returned once."""

    plaintext, prefix, digest = new_api_key()
    key = ApiKey(
        user_id=user.id, name=payload.name, prefix=prefix, key_hash=digest, scopes=payload.scopes
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    return ApiKeyCreated(
        id=str(key.id),
        name=key.name,
        prefix=key.prefix,
        scopes=key.scopes,
        created_at=key.created_at.isoformat(),
        key=plaintext,
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: uuid.UUID, user: CurrentUser, db: Annotated[DbSession, Depends(get_db)]
) -> Response:
    """Revoke an API key."""

    key = db.get(ApiKey, key_id)
    if key is None or key.user_id != user.id:
        raise AuthError("not-found")
    key.revoked_at = utcnow()
    key.is_active = False
    db.add(key)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
