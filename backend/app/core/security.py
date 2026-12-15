"""Passwords, token signing and PKCE.

The token shapes follow Endurain's documented contract: HS256 JWTs, ``typ`` of
``at+jwt`` for an access token and ``rt+jwt`` for a refresh token, each signed
with a key of its own derived from the server secret, each with its own
audience, so one can never stand in for the other.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Literal

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_password_hash = PasswordHash.recommended()

ACCESS_TYP = "at+jwt"
REFRESH_TYP = "rt+jwt"


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""

    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Check a password against its hash."""

    try:
        return _password_hash.verify(password, hashed)
    except Exception:
        return False


def _derive(kind: str) -> bytes:
    """Derive one signing key from the server secret."""

    return hmac.new(
        get_settings().secret_key.encode("utf-8"),
        f"fitness-unified:{kind}".encode("utf-8"),
        hashlib.sha256,
    ).digest()


def _now() -> datetime:
    from app.core.db import utcnow

    return utcnow()


def create_token(
    *,
    kind: Literal["access", "refresh"],
    subject: str,
    session_id: str,
    client_type: str,
    expires_in: timedelta,
    extra: dict[str, Any] | None = None,
) -> str:
    """Sign an access or refresh token."""

    settings = get_settings()
    now = _now()
    if kind == "access":
        typ = ACCESS_TYP
        aud = settings.issuer
        key = _derive("access")
    else:
        typ = REFRESH_TYP
        aud = f"{settings.issuer}{settings.root_path}/auth/refresh"
        key = _derive("refresh")

    payload: dict[str, Any] = {
        "iss": settings.issuer,
        "aud": aud,
        "sub": subject,
        "sid": session_id,
        "client_type": client_type,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + expires_in).timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, key, algorithm="HS256", headers={"typ": typ, "kid": kind})


def decode_token(token: str, *, kind: Literal["access", "refresh"]) -> dict[str, Any]:
    """Verify a token and return its claims, raising ``jwt.PyJWTError`` when bad."""

    settings = get_settings()
    if kind == "access":
        key = _derive("access")
        aud = settings.issuer
        typ = ACCESS_TYP
    else:
        key = _derive("refresh")
        aud = f"{settings.issuer}{settings.root_path}/auth/refresh"
        typ = REFRESH_TYP

    claims = jwt.decode(
        token,
        key,
        algorithms=["HS256"],
        audience=aud,
        issuer=settings.issuer,
        leeway=60,
        options={"require": ["exp", "iat", "sub", "aud", "iss"]},
    )
    header = jwt.get_unverified_header(token)
    if header.get("typ") != typ:
        raise jwt.InvalidTokenError("wrong token kind")
    return claims


def pkce_s256(verifier: str) -> str:
    """Return the S256 challenge for a PKCE verifier."""

    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def pkce_matches(verifier: str, challenge: str) -> bool:
    """Check a PKCE verifier against a stored S256 challenge."""

    if not verifier or not challenge:
        return False
    return hmac.compare_digest(pkce_s256(verifier), challenge)


def new_device_id() -> str:
    """Mint a device id in the shape Endurain documents: 43 URL-safe characters."""

    return secrets.token_urlsafe(32)[:43]


def new_api_key() -> tuple[str, str, str]:
    """Mint an API key, returning ``(plaintext, prefix, sha256 hash)``."""

    body = secrets.token_urlsafe(32)
    plaintext = f"fu_{body}"
    prefix = plaintext[:11]
    return plaintext, prefix, hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def hash_secret(value: str) -> str:
    """Hash a secret for storage."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()
