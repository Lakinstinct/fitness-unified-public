"""Request dependencies: who is calling, and with what authority."""

from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.core.db import get_db, utcnow
from app.core.security import decode_token, hash_secret
from app.modules.auth.models import ApiKey, Session as AuthSession
from app.modules.users.models import User

DbDep = Annotated[DbSession, Depends(get_db)]


class AuthError(HTTPException):
    """A 401 in the shape Endurain documents."""

    def __init__(self, code: str, scheme: str = "Bearer") -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"type": f"urn:fu:error:{code}", "title": code},
            headers={"WWW-Authenticate": scheme},
        )


def _user_from_access_token(db: DbSession, token: str) -> tuple[User, AuthSession]:
    try:
        claims = decode_token(token, kind="access")
    except jwt.PyJWTError as exc:
        raise AuthError("invalid-token") from exc

    session = db.get(AuthSession, uuid.UUID(claims["sid"]))
    if session is None or session.ended_at is not None:
        raise AuthError("invalid-token")
    now = utcnow()
    if session.absolute_expires_at and session.absolute_expires_at < now:
        raise AuthError("invalid-token")
    if session.idle_expires_at and session.idle_expires_at < now:
        raise AuthError("invalid-token")

    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AuthError("invalid-token")
    return user, session


def _user_from_api_key(db: DbSession, token: str) -> User:
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_secret(token)))
    if key is None or not key.is_active or key.revoked_at is not None:
        raise AuthError("invalid-token")
    user = db.get(User, key.user_id)
    if user is None or not user.is_active:
        raise AuthError("invalid-token")
    key.last_used_at = utcnow()
    db.add(key)
    db.commit()
    return user


#: The cookie openGym's own front end keeps its session in (see
#: ``app.modules.opengym_compat``). Its value is a refresh token, so the merged
#: API can accept the vendored app's session without a second sign-in.
SESSION_COOKIE = "fu_session"


def current_user(
    request: Request,
    db: DbDep,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    """Resolve the caller from a bearer token, an API key, or the app's cookie."""

    if not authorization or not authorization.lower().startswith("bearer "):
        cookie = request.cookies.get(SESSION_COOKIE)
        if cookie:
            try:
                claims = decode_token(cookie, kind="refresh")
            except jwt.PyJWTError as exc:
                raise AuthError("invalid-token", scheme="Bearer") from exc
            session = db.get(AuthSession, uuid.UUID(claims["sid"]))
            if session is None or session.ended_at is not None:
                raise AuthError("invalid-token", scheme="Bearer")
            user = db.get(User, uuid.UUID(claims["sub"]))
            if user is None or not user.is_active or user.deleted_at is not None:
                raise AuthError("invalid-token", scheme="Bearer")
            request.state.auth_session = session
            return user
        raise AuthError("invalid-token", scheme="Bearer")
    token = authorization.split(" ", 1)[1].strip()

    if token.startswith("fu_"):
        user = _user_from_api_key(db, token)
        request.state.api_key = True
        return user

    user, session = _user_from_access_token(db, token)
    request.state.auth_session = session
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def check_origin(request: Request) -> None:
    """Refuse a web cookie request from a foreign origin.

    Mobile clients are exempt: they carry their refresh token in the body and
    read no cookie.
    """

    from app.core.config import get_settings

    origin = request.headers.get("origin")
    allowed = get_settings().allowed_origins
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"type": "urn:fu:error:permission-denied", "title": "permission-denied"},
        )
    if origin is None or origin not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"type": "urn:fu:error:permission-denied", "title": "permission-denied"},
        )


def client_type_of(value: Annotated[str | None, Header(alias="X-Client-Type")]) -> str:
    """Read and validate the client type header."""

    if value not in ("web", "mobile"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"type": "urn:fu:error:invalid-client-type", "title": "invalid-client-type"},
        )
    return value
