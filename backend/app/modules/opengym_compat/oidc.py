"""Sign in with an identity provider (OIDC), as openGym's client expects.

openGym's sign-in screen shows an SSO button when the server advertises one, and
leaves for `/api/oidc/start`; the callback comes back to the app with `?oidc=ok`
or `?oidc-error=<code>`. Its admin panel (`/api/admin/oidc`) shows what the server
was told and what it found at the provider.

The substitute for a hosted identity provider is a self-hosted one: Authentik,
Keycloak or Zitadel, all open source and free, run beside this app. Nothing here
needs an account with anyone.

Configuration is the environment (`FU_OIDC_*`), the same way openGym takes its
`OIDC_*`: an issuer URL, a client id, and a client secret for a confidential
client. The client is created in the provider's own admin screen, which is the one
step a person does once.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import secrets
import uuid
from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import quote, urlencode

import jwt
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import DateTime, ForeignKey, String, select
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column

from app.core.config import get_settings
from app.core.db import Base, TimestampMixin, get_db, utcnow
from app.core.security import hash_password
from app.modules.opengym_compat.routes import _current, _public_user, _sign_in
from app.modules.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["opengym-oidc"])

STATE_MINUTES = 10
# The phone's one-time handoff: how long the app has to trade the code it came back
# with for a session. Short, because it travels through a URL scheme.
HANDOFF_MINUTES = 5
# The addresses the phone may be sent back to. A fixed list, checked before anything
# else: an address that is not on it is exactly where a code must never go.
APP_RETURNS = ("opengym://oidc",)


class OpenGymOidcLink(TimestampMixin, Base):
    """One provider identity, bound to one profile."""

    __tablename__ = "opengym_oidc_links"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    __table_args__ = (__import__("sqlalchemy").UniqueConstraint("issuer", "subject"),)


class OpenGymOidcState(Base, TimestampMixin):
    """A sign-in in flight: the state, the nonce and the PKCE verifier."""

    __tablename__ = "opengym_oidc_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    # Set when the ceremony was started from Settings to attach the provider to the
    # profile already signed in, rather than to sign somebody in.
    link_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    expires_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)
    # web | app | link | reauth. Only 'app' changes where the callback ends up.
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="web", server_default="web")
    # The phone's half of the app flow: where to come back to, the PKCE challenge it
    # made, and the state it will check on the way in.
    app_return: Mapped[str | None] = mapped_column(String(64))
    app_challenge: Mapped[str | None] = mapped_column(String(128))
    app_astate: Mapped[str | None] = mapped_column(String(128))


class OpenGymOidcHandoff(Base, TimestampMixin):
    """The one-time code the phone trades for a session.

    It is good only together with the verifier the app made and never sent, so
    another app that catches the URL scheme gets nothing usable.
    """

    __tablename__ = "opengym_oidc_handoffs"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def configured() -> bool:
    settings = get_settings()
    return bool(settings.oidc_issuer and settings.oidc_client_id)


def public_config() -> dict[str, Any] | None:
    """What openGym's client needs to show the button, or None when there is none."""

    if not configured():
        return None
    settings = get_settings()
    return {
        "label": settings.oidc_label or "SSO",
        **({"only": True} if settings.oidc_only else {}),
    }


def _client_module() -> Any:
    """The HTTP client used to reach the provider. Tests replace this."""

    import httpx

    return httpx


def _discovery() -> dict[str, Any]:
    """The provider's own description of itself, cached for ten minutes."""

    httpx = _client_module()

    settings = get_settings()
    issuer = settings.oidc_issuer.rstrip("/")
    cached = _DISCOVERY.get(issuer)
    if cached is not None and cached[0] > utcnow():
        return cached[1]
    answer = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=5.0)
    answer.raise_for_status()
    document = answer.json()
    _DISCOVERY[issuer] = (utcnow() + timedelta(minutes=10), document)
    return document


_DISCOVERY: dict[str, tuple[Any, dict[str, Any]]] = {}


_JWKS: dict[str, tuple[Any, list[dict[str, Any]]]] = {}


def _jwks(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The provider's signing keys, cached for ten minutes."""

    uri = document["jwks_uri"]
    cached = _JWKS.get(uri)
    if cached is not None and cached[0] > utcnow():
        return cached[1]
    answer = _client_module().get(uri, timeout=5.0)
    answer.raise_for_status()
    keys = answer.json().get("keys") or []
    _JWKS[uri] = (utcnow() + timedelta(minutes=10), keys)
    return keys


def _signing_key(document: dict[str, Any], token: str) -> Any:
    """The key that signed this token, by its kid."""

    header = jwt.get_unverified_header(token)
    keys = _jwks(document)
    kid = header.get("kid")
    for jwk in keys:
        if kid and jwk.get("kid") != kid:
            continue
        return jwt.PyJWK(jwk, algorithm=header.get("alg") or "RS256").key
    raise ValueError("no signing key matches")


def _redirect_uri(request: Request) -> str:
    host = request.headers.get("host") or request.url.netloc
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{scheme}://{host}/api/oidc/callback"


def _back(base: str, code: str) -> RedirectResponse:
    return RedirectResponse(f"{base}/?oidc-error={code}", status_code=303)


@router.post("/oidc/link")
def link_start(request: Request, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """Give Settings the address that attaches the provider to this profile."""

    user = _current(request, db)
    if user is None:
        return {"error": "not signed in"}
    if not configured():
        return {"error": "this instance has no identity provider", "code": "off"}
    return {"url": f"/api/oidc/start?mode=link", "user": user.username}


@router.post("/oidc/unlink")
def unlink(request: Request, db: Annotated[DbSession, Depends(get_db)]) -> dict[str, Any]:
    """Detach the provider identity from this profile.

    Refused when the provider is the only way in: a profile with no password and no
    passkey would be locked out of itself.
    """

    user = _current(request, db)
    if user is None:
        return {"error": "not signed in"}
    links = db.scalars(select(OpenGymOidcLink).where(OpenGymOidcLink.user_id == user.id)).all()
    if not links:
        return {"ok": True, "linked": 0}
    if not user.hashed_password:
        from app.modules.opengym_compat.passkeys import OpenGymCredential

        passkeys = db.scalar(
            select(__import__("sqlalchemy").func.count())
            .select_from(OpenGymCredential)
            .where(OpenGymCredential.user_id == user.id)
        )
        if not passkeys:
            return {"error": "set a password or add a passkey first", "code": "last-way-in"}
    for row in links:
        db.delete(row)
    db.commit()
    return {"ok": True, "linked": 0}


@router.get("/oidc/start")
def start(
    request: Request,
    db: Annotated[DbSession, Depends(get_db)],
    mode: str | None = None,
    return_: str | None = None,
    challenge: str | None = None,
    astate: str | None = None,
) -> Any:
    """Send the browser, or the phone's system browser, to the provider.

    ``mode=app`` is the phone's flow (``web/src/lib/oidc-app.js``): the app opens the
    system browser, the provider comes back to the callback here, and the callback
    sends the browser to the app's own scheme with a one-time code. The code is only
    good with the verifier the app kept, so another app that catches the scheme
    cannot use it.
    """

    settings = get_settings()
    if not configured():
        return RedirectResponse("/?oidc-error=off", status_code=303)
    if mode is None:
        mode = request.query_params.get("mode") or "web"
    if mode not in ("web", "app", "link", "reauth"):
        return JSONResponse(status_code=400, content={"error": "unknown mode", "code": "oidc-mode"})
    app: dict[str, str] | None = None
    if mode == "app":
        wanted = return_ or request.query_params.get("return") or ""
        made = challenge or request.query_params.get("challenge") or ""
        kept = astate or request.query_params.get("astate") or ""
        if wanted not in APP_RETURNS:
            return JSONResponse(
                status_code=400,
                content={"error": "that return address is not allowed", "code": "oidc-return"},
            )
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", made) or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", kept):
            return JSONResponse(
                status_code=400, content={"error": "bad app parameters", "code": "oidc-app"}
            )
        app = {"return": wanted, "challenge": made, "astate": kept}
    try:
        document = _discovery()
    except Exception:  # noqa: BLE001 - a provider that does not answer is not a crash
        return RedirectResponse("/?oidc-error=provider", status_code=303)

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)[:64]
    challenge = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
    linking = _current(request, db) if mode == "link" else None
    db.add(
        OpenGymOidcState(
            state=state,
            nonce=nonce,
            verifier=verifier,
            expires_at=utcnow() + timedelta(minutes=STATE_MINUTES),
            link_user_id=linking.id if linking else None,
            mode=mode,
            app_return=(app or {}).get("return"),
            app_challenge=(app or {}).get("challenge"),
            app_astate=(app or {}).get("astate"),
        )
    )
    db.commit()

    params = {
        "response_type": "code",
        "client_id": settings.oidc_client_id,
        "redirect_uri": _redirect_uri(request),
        "scope": settings.oidc_scopes,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return RedirectResponse(f"{document['authorization_endpoint']}?{urlencode(params)}", status_code=303)


def _take_state(db: DbSession, state: str | None) -> OpenGymOidcState | None:
    if not state:
        return None
    row = db.get(OpenGymOidcState, state)
    if row is None:
        return None
    db.delete(row)
    db.commit()
    if row.expires_at < utcnow():
        return None
    return row


def _unique_name(db: DbSession, wanted: str) -> str:
    base = (wanted or "member").strip()[:40] or "member"
    candidate = base
    suffix = 1
    while db.scalar(select(User).where(User.username == candidate)) is not None:
        suffix += 1
        candidate = f"{base}{suffix}"
    return candidate


@router.get("/oidc/callback")
def callback(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Take the provider's answer and sign the profile in."""

    settings = get_settings()
    if not configured():
        return RedirectResponse("/?oidc-error=off", status_code=303)
    if error or not code:
        return RedirectResponse(f"/?oidc-error={error or 'provider'}", status_code=303)

    row = _take_state(db, state)
    if row is None:
        return RedirectResponse("/?oidc-error=state", status_code=303)

    httpx = _client_module()

    try:
        document = _discovery()
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": _redirect_uri(request),
            "client_id": settings.oidc_client_id,
            "code_verifier": row.verifier,
        }
        headers = {"Accept": "application/json"}
        if settings.oidc_client_secret:
            form["client_secret"] = settings.oidc_client_secret
        token_answer = httpx.post(document["token_endpoint"], data=form, headers=headers, timeout=10.0)
        token_answer.raise_for_status()
        tokens = token_answer.json()
    except Exception:  # noqa: BLE001
        return RedirectResponse("/?oidc-error=token", status_code=303)

    id_token = tokens.get("id_token")
    if not id_token:
        return RedirectResponse("/?oidc-error=token", status_code=303)
    try:
        claims = jwt.decode(
            id_token,
            _signing_key(document, id_token),
            algorithms=document.get("id_token_signing_alg_values_supported", ["RS256"]),
            audience=settings.oidc_client_id,
            issuer=document.get("issuer", settings.oidc_issuer),
            options={"require": ["exp", "iat", "sub"]},
        )
    except Exception:  # noqa: BLE001 - a bad token is a refused sign-in, not a 500
        return RedirectResponse("/?oidc-error=verify", status_code=303)
    if claims.get("nonce") and claims["nonce"] != row.nonce:
        return RedirectResponse("/?oidc-error=nonce", status_code=303)

    issuer = str(claims.get("iss") or settings.oidc_issuer)
    subject = str(claims["sub"])
    email = str(claims.get("email") or "") or None
    email_verified = bool(claims.get("email_verified"))

    if row.link_user_id is not None:
        # Started from Settings: attach this identity to the profile that asked,
        # rather than signing anyone in as somebody else.
        holder = db.get(User, row.link_user_id)
        if holder is None:
            return RedirectResponse("/?oidc-error=state", status_code=303)
        existing = db.scalar(
            select(OpenGymOidcLink).where(
                OpenGymOidcLink.issuer == issuer, OpenGymOidcLink.subject == subject
            )
        )
        if existing is not None and existing.user_id != holder.id:
            return RedirectResponse("/?oidc-error=linked", status_code=303)
        if existing is None:
            db.add(
                OpenGymOidcLink(user_id=holder.id, issuer=issuer, subject=subject, email=email)
            )
            db.commit()
        return RedirectResponse("/?oidc=linked", status_code=303)

    link = db.scalar(
        select(OpenGymOidcLink).where(
            OpenGymOidcLink.issuer == issuer, OpenGymOidcLink.subject == subject
        )
    )
    user: User | None = db.get(User, link.user_id) if link else None
    if user is None and email and email_verified:
        user = db.scalar(select(User).where(User.email == email))
    if user is None:
        first = db.scalar(select(User).limit(1)) is None
        user = User(
            username=_unique_name(db, claims.get("preferred_username") or (email or "").split("@")[0]),
            hashed_password="",  # the provider is the way in; a password can be set later
            email=email if email_verified else None,
            is_admin=first,
            is_owner=first,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    if not user.is_active or user.deleted_at is not None:
        return RedirectResponse("/?oidc-error=disabled", status_code=303)

    if link is None:
        db.add(
            OpenGymOidcLink(
                user_id=user.id, issuer=issuer, subject=subject, email=email
            )
        )
        db.commit()
    user.last_login_at = utcnow()
    db.add(user)
    db.commit()

    from app.modules.opengym_compat.account import audit

    audit(db, "auth.oidc.signin", actor=user, msg=issuer)
    db.commit()

    if row.mode == "app" and row.app_return:
        # The phone is waiting on its own scheme with the verifier it kept. The code
        # is single use and short lived, and useless without that verifier.
        handoff = secrets.token_urlsafe(24)
        db.add(
            OpenGymOidcHandoff(
                code=handoff,
                user_id=user.id,
                challenge=row.app_challenge or "",
                expires_at=utcnow() + timedelta(minutes=HANDOFF_MINUTES),
            )
        )
        db.commit()
        return RedirectResponse(
            f"{row.app_return}?code={handoff}&astate={quote(row.app_astate or '', safe='')}",
            status_code=303,
        )

    redirect = RedirectResponse("/?oidc=ok", status_code=303)
    _sign_in(db, user, redirect)
    return redirect


@router.post("/oidc/app/redeem")
def app_redeem(request: Request, db: Annotated[DbSession, Depends(get_db)], body: dict[str, Any]) -> Any:
    """The phone trades its one-time code and its verifier for a session token.

    The token is the same one ``/api/v1/auth/login`` hands a phone: an access token
    for the API, with the refresh token beside it so the app can keep the session
    alive without signing in again.
    """

    from fastapi import Response as PlainResponse

    from app.modules.auth.models import Session as AuthSession
    from app.modules.auth.routes import _issue_tokens

    code = body.get("code") if isinstance(body, dict) else None
    verifier = body.get("verifier") if isinstance(body, dict) else None
    refused = JSONResponse(
        status_code=400,
        content={"error": "that sign-in has expired, try again", "code": "oidc-invalid"},
    )
    if not isinstance(code, str) or not code:
        return refused
    handoff = db.get(OpenGymOidcHandoff, code)
    if handoff is None:
        return refused
    # Single use, whether or not the verifier matches: a code that was presented is spent.
    db.delete(handoff)
    db.commit()
    if handoff.expires_at < utcnow():
        return refused
    if not isinstance(verifier, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier):
        return refused
    made = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
    if not secrets.compare_digest(made, handoff.challenge):
        return refused

    user = db.get(User, handoff.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return refused
    session = AuthSession(user_id=user.id, client_type="mobile", state="active")
    db.add(session)
    db.flush()
    issued = _issue_tokens(db, session, user, PlainResponse(), "mobile")
    return {
        "token": issued["access_token"],
        "user": _public_user(user),
        "refresh_token": issued.get("refresh_token"),
        "session_id": issued["session_id"],
        "expires_in": issued["expires_in"],
    }


@router.get("/admin/oidc")
def admin_state(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """What openGym's admin panel shows: what the server was told, and what it found."""

    user = _current(request, db)
    if user is None:
        response.status_code = 401
        return {"error": "not signed in"}
    if not user.is_admin:
        response.status_code = 403
        return {"error": "admin only"}
    settings = get_settings()
    state: dict[str, Any] = {
        "issuer": settings.oidc_issuer or None,
        "clientId": settings.oidc_client_id or None,
        "confidential": bool(settings.oidc_client_secret),
        "redirectUri": _redirect_uri(request),
        "scopes": settings.oidc_scopes.split(),
        "groupsClaim": settings.oidc_groups_claim,
        "allowedGroups": [g for g in (settings.oidc_allowed_groups or "").split(",") if g],
        "roleRules": 0,
        "only": settings.oidc_only,
        "linkByEmail": True,
        "logout": False,
        "logoutAsked": False,
        "label": settings.oidc_label or "SSO",
        "keys": 0,
        "algs": [],
        "linked": db.scalar(
            select(__import__("sqlalchemy").func.count()).select_from(OpenGymOidcLink)
        )
        or 0,
        "reachable": False,
        "lastOk": None,
        "lastError": None,
        "lastErrorAt": None,
        "plainHttp": bool(settings.oidc_issuer and settings.oidc_issuer.startswith("http://")),
    }
    if not configured():
        return state
    try:
        document = _discovery()
        keys = _jwks(document)
        state["reachable"] = True
        state["keys"] = len(keys)
        state["algs"] = document.get("id_token_signing_alg_values_supported", [])
    except Exception as problem:  # noqa: BLE001
        state["lastError"] = str(problem)[:200]
        state["lastErrorAt"] = utcnow().isoformat()
    return state


@router.post("/admin/oidc/check")
def admin_check(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Ask the provider again, now."""

    _DISCOVERY.clear()
    _JWKS.clear()
    return admin_state(request, response, db)
