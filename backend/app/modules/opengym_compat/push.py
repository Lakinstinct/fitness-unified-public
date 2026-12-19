"""Push notifications: Web Push, with keys this server makes for itself.

openGym's client asks the server for a public key, subscribes through the browser's
Push API, and the server sends encrypted pushes to that endpoint. The usual way to
do this is Firebase Cloud Messaging, which means a Google project and its
credentials; the open way is the Web Push protocol directly, signed with VAPID, and
that is what this module does. No account, no third party in the middle: the keys
are generated on this server the first time they are needed and kept beside its data.

What is stored is only what the protocol needs: the endpoint, and the two keys the
browser handed out. A push that comes back 404 or 410 means the subscription is
gone, so the row is removed rather than retried for ever.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Annotated, Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import ForeignKey, String, select
from sqlalchemy.orm import Mapped, Session as DbSession, mapped_column

from app.core.config import get_settings
from app.core.db import Base, TimestampMixin, get_db, get_session_factory
from app.modules.opengym_compat.routes import _current
from app.modules.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/push", tags=["opengym-push"])

KEY_RE = re.compile(r"^[A-Za-z0-9_-]{16,200}$")
ENDPOINT_RE = re.compile(r"^https://[^\s]+$")
MAX_PER_USER = 10


class OpenGymPushSub(TimestampMixin, Base):
    """One browser or phone that asked to be notified."""

    __tablename__ = "opengym_push_subs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200), nullable=False)
    auth: Mapped[str] = mapped_column(String(100), nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(64))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _key_paths() -> tuple[Path, Path]:
    root = Path(get_settings().data_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root / "vapid-private.pem", root / "vapid-public.txt"


def vapid_keys() -> tuple[str, str]:
    """The server's VAPID key pair, made once and kept: (private PEM, public b64url)."""

    private_path, public_path = _key_paths()
    if private_path.exists() and public_path.exists():
        return private_path.read_text(), public_path.read_text().strip()

    key = ec.generate_private_key(ec.SECP256R1())
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    numbers = key.public_key().public_numbers()
    public = _b64(b"\x04" + numbers.x.to_bytes(32, "big") + numbers.y.to_bytes(32, "big"))

    private_path.write_text(private_pem)
    os.chmod(private_path, 0o600)
    public_path.write_text(public)
    return private_pem, public


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}


class SubscriptionIn(BaseModel):
    subscription: dict[str, Any] | None = None
    deviceId: str | None = None


class EndpointIn(BaseModel):
    endpoint: str | None = None


@router.get("/public-key")
def public_key() -> dict[str, str]:
    """What the browser needs to subscribe. Not a secret: it is sent in every push."""

    _private, public = vapid_keys()
    return {"key": public}


@router.post("/subscribe")
def subscribe(
    payload: SubscriptionIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Store one subscription. Re-sending the same endpoint keeps its row."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    sub = payload.subscription or {}
    endpoint = str(sub.get("endpoint") or "")
    keys = sub.get("keys") or {}
    p256dh = str(keys.get("p256dh") or "")
    auth = str(keys.get("auth") or "")
    if not endpoint or not p256dh or not auth:
        return _fail(response, 400, "invalid subscription", "bad-subscription")
    if not ENDPOINT_RE.match(endpoint):
        return _fail(response, 400, "the endpoint must be an https address", "bad-endpoint")
    if not KEY_RE.match(p256dh) or not KEY_RE.match(auth):
        return _fail(response, 400, "the subscription keys are not the right shape", "bad-keys")

    row = db.scalar(select(OpenGymPushSub).where(OpenGymPushSub.endpoint == endpoint))
    if row is None:
        held = len(
            db.scalars(select(OpenGymPushSub).where(OpenGymPushSub.user_id == user.id)).all()
        )
        if held >= MAX_PER_USER:
            return _fail(response, 409, "too many devices are subscribed", "too-many")
        row = OpenGymPushSub(
            user_id=user.id, endpoint=endpoint, p256dh=p256dh, auth=auth, device_id=payload.deviceId
        )
    elif row.user_id != user.id:
        # The endpoint alone is a URL: whoever learns it must not be able to re-file it
        # as theirs, which would send the owner's alerts to their device instead.
        return _fail(response, 409, "that subscription belongs to another profile", "owned")
    else:
        row.p256dh = p256dh
        row.auth = auth
    db.add(row)
    db.commit()
    return {"ok": True, "devices": _count(db, user)}


def _count(db: DbSession, user: User) -> int:
    return len(db.scalars(select(OpenGymPushSub).where(OpenGymPushSub.user_id == user.id)).all())


@router.get("/status")
def subscription_status(
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
    endpoint: str | None = None,
) -> dict[str, Any]:
    """Whether this browser's endpoint is still subscribed, and which device it is filed as.

    openGym's client asks before it subscribes again: a row the server has no device id for,
    or has under another one, is sent again with this browser's id, so the rest-timer alert
    reaches the browser that asked for it and not every device on the account.
    """

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    row = db.scalar(
        select(OpenGymPushSub).where(
            OpenGymPushSub.user_id == user.id, OpenGymPushSub.endpoint == (endpoint or "")
        )
    )
    return {
        "subscribed": row is not None,
        "deviceId": row.device_id if row is not None else None,
        "devices": _count(db, user),
    }


# The rest timer. openGym's client books the end of a rest with the server so that a tab
# suspended in the background still announces it; one timer per device, because the phone in a
# gym and a laptop on a desk are two people's rests, not one account's.
#
# It lives in this process. A restart loses a pending timer, and a second worker would not see it;
# that is honest for a single-container install and written down in docs/WIRING.md. A durable job
# (the import_jobs shape, polled by a worker) is the real fix.
_REST_TIMERS: dict[tuple[str, str], Any] = {}
MAX_REST_SECONDS = 3600


class RestTimerIn(BaseModel):
    seconds: int | None = None
    deviceId: str | None = None
    next: str | None = None


@router.post("/rest-timer")
async def rest_timer(
    payload: RestTimerIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Book a push for when this device's rest ends, replacing any timer it already had."""

    import asyncio

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    seconds = payload.seconds or 0
    if seconds < 1 or seconds > MAX_REST_SECONDS:
        return _fail(response, 400, f"seconds must be between 1 and {MAX_REST_SECONDS}", "bad-seconds")
    key = (str(user.id), (payload.deviceId or "").strip())
    previous = _REST_TIMERS.pop(key, None)
    if previous is not None:
        previous.cancel()
    body = (payload.next or "").strip()[:180]
    user_id = user.id

    async def fire() -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        _REST_TIMERS.pop(key, None)
        session = get_session_factory()()
        try:
            send_to_user(session, user_id, {
                "title": "Rest over",
                "body": body or "Time for your next set.",
                "tag": "rest-timer",
                "url": "/workout",
            })
        except Exception:  # a push that cannot go out is not the timer's failure
            logger.warning("rest-timer push failed", exc_info=True)
        finally:
            session.close()

    _REST_TIMERS[key] = asyncio.create_task(fire())
    return {"ok": True, "seconds": seconds, "device": key[1]}


@router.post("/rest-timer/cancel")
async def cancel_rest_timer(
    payload: RestTimerIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Drop this device's pending timer: the rest was ended, skipped or never started."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    key = (str(user.id), (payload.deviceId or "").strip())
    task = _REST_TIMERS.pop(key, None)
    if task is not None:
        task.cancel()
    return {"ok": True, "cancelled": task is not None}


@router.post("/unsubscribe")
def unsubscribe(
    payload: EndpointIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    for row in db.scalars(
        select(OpenGymPushSub).where(
            OpenGymPushSub.user_id == user.id, OpenGymPushSub.endpoint == (payload.endpoint or "")
        )
    ).all():
        db.delete(row)
    db.commit()
    return {"ok": True, "devices": _count(db, user)}


def send_to_user(db: DbSession, user_id: uuid.UUID, payload: dict[str, Any]) -> dict[str, int]:
    """Send one notification to every device this profile has.

    A device that answers 404 or 410 is gone for good, so its row is removed; any
    other failure is left alone and retried next time.
    """

    from pywebpush import WebPushException, webpush

    private_pem, public = vapid_keys()
    rows = db.scalars(select(OpenGymPushSub).where(OpenGymPushSub.user_id == user_id)).all()
    sent = 0
    removed = 0
    for row in rows:
        try:
            webpush(
                subscription_info={
                    "endpoint": row.endpoint,
                    "keys": {"p256dh": row.p256dh, "auth": row.auth},
                },
                data=json.dumps(payload),
                vapid_private_key=private_pem,
                vapid_claims={"sub": "mailto:admin@localhost", "aud": _audience(row.endpoint)},
                timeout=10,
            )
            sent += 1
        except WebPushException as problem:
            status = getattr(getattr(problem, "response", None), "status_code", None)
            if status in (404, 410):
                db.delete(row)
                removed += 1
            else:
                logger.warning("push failed: %s", problem)
    if removed:
        db.commit()
    return {"sent": sent, "removed": removed, "devices": len(rows) - removed}


def _audience(endpoint: str) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(endpoint)
    return f"{parsed.scheme}://{parsed.netloc}"


@router.post("/test")
def test_push(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Send the test notification openGym's Settings offers."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    result = send_to_user(
        db, user.id, {"title": "Fitness Unified", "body": "Notifications are working.", "tag": "test"}
    )
    return {"ok": True, **result}
