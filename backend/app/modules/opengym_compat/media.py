"""openGym's media store: the bytes behind photos, videos and custom exercise media.

openGym keeps a file per profile under its data directory, named by the sha256 the
client computed, and its client uploads only what the server says it is missing.
This is that, on the merged backend's data directory:

    PUT  /api/media/{hash}    the raw bytes, checked against the hash they claim
    GET  /api/media/{hash}    the bytes, only ever the caller's own
    POST /api/media/missing   which of these hashes this profile does not have
    POST /api/media/sweep     drop files the profile's document no longer references

The checks are the ones that matter and nothing more: the hash must match the
bytes (so a file cannot be smuggled in under another name), the size is capped by
the same setting as an activity upload, and the type is read from the file's own
magic bytes rather than from the name or the content type the client sent. A file
that is not one of the eight kinds the client can make is refused.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.core.db import get_db
from app.modules.opengym_compat.routes import OpenGymState, _current

router = APIRouter(prefix="/api/media", tags=["opengym-media"])

HASH_RE = re.compile(r"^[0-9a-f]{64}$")

# The eight kinds the client can produce (frontend/src/lib/media-refs.js MEDIA_MIMES).
# Read from the bytes, never from the name: a .jpg that is really a zip is not a jpg.
SIGNATURES: list[tuple[bytes, str, str]] = [
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"GIF87a", "image/gif", "gif"),
    (b"GIF89a", "image/gif", "gif"),
    (b"RIFF", "image/webp", "webp"),  # checked further below: RIFF....WEBP
    (b"\x1a\x45\xdf\xa3", "video/webm", "webm"),
    (b"RIFF", "audio/wav", "wav"),
]
ISO_BRANDS = {b"ftypisom", b"ftypmp42", b"ftypM4V", b"ftypqt", b"ftypmp41"}


def _sniff(data: bytes) -> tuple[str, str] | None:
    """The type and extension of these bytes, or None when it is not one of ours."""

    if len(data) < 12:
        return None
    if data[4:12] == b"ftyp" + data[8:12] and data[8:12] in {b"isom", b"mp42", b"qt  ", b"M4V "}:
        return ("video/quicktime", "mov") if data[8:12] == b"qt  " else ("video/mp4", "mp4")
    if data[0:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    if data[0:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav", "wav"
    for signature, mime, ext in SIGNATURES:
        if data.startswith(signature):
            return mime, ext
    return None


def _root() -> Path:
    return Path(get_settings().data_dir) / "uploads"


def _folder(user_id: uuid.UUID) -> Path:
    path = _root() / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _find(user_id: uuid.UUID, digest: str) -> Path | None:
    folder = _root() / str(user_id)
    if not folder.is_dir():
        return None
    for candidate in folder.glob(f"{digest}.*"):
        return candidate
    return None


def find_file(user_id: uuid.UUID, digest: str) -> Path | None:
    """One of a profile's files, by its sha256. For the reads that are not the owner's own
    (a trainer's progress-photo read, which re-checks the grant before it asks for this)."""

    if not HASH_RE.match(digest or ""):
        return None
    return _find(user_id, digest)


def _fail(response: Response, status: int, error: str, code: str | None = None) -> dict:
    response.status_code = status
    return {"error": error, **({"code": code} if code else {})}


class MissingIn(BaseModel):
    hashes: list[str] | None = None


@router.put("/{digest}")
async def upload(
    digest: str,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Store one file, if it is what it says it is."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    if not HASH_RE.match(digest):
        return _fail(response, 400, "the name must be a lowercase sha256", "bad-hash")

    limit = get_settings().max_upload_bytes
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > limit:
        return _fail(response, 413, "that file is too large", "too-large")

    data = await request.body()
    if not data:
        return _fail(response, 400, "no bytes", "empty")
    if len(data) > limit:
        return _fail(response, 413, "that file is too large", "too-large")
    actual = hashlib.sha256(data).hexdigest()
    if actual != digest:
        return _fail(response, 400, "the bytes do not match the hash", "hash-mismatch")

    sniffed = _sniff(data)
    if sniffed is None:
        return _fail(response, 415, "that is not a picture, video or sound this app makes", "bad-type")
    mime, extension = sniffed

    existing = _find(user.id, digest)
    if existing is not None:
        return {"ok": True, "hash": digest, "size": existing.stat().st_size, "mime": mime, "existed": True}

    target = _folder(user.id) / f"{digest}.{extension}"
    target.write_bytes(data)
    return {"ok": True, "hash": digest, "size": len(data), "mime": mime}


@router.get("/{digest}")
def download(
    digest: str,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> Any:
    """One file, from the caller's own folder only."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    if not HASH_RE.match(digest):
        return _fail(response, 404, "no such file", "media-missing")
    path = _find(user.id, digest)
    if path is None:
        return _fail(response, 404, "no such file", "media-missing")
    return FileResponse(
        path,
        headers={
            "ETag": f'"{digest}"',
            "Cache-Control": "private, max-age=31536000, immutable",
        },
    )


@router.post("/missing")
def missing(
    payload: MissingIn,
    request: Request,
    response: Response,
    db: Annotated[DbSession, Depends(get_db)],
) -> dict[str, Any]:
    """Which of these this profile does not have, so a device uploads only those."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    hashes = payload.hashes or []
    if len(hashes) > 1000 or any(not HASH_RE.match(h or "") for h in hashes):
        return _fail(
            response, 400, "hashes must be at most 1000 lowercase sha256 strings", "bad-request"
        )
    return {"missing": [h for h in hashes if _find(user.id, h) is None]}


@router.post("/sweep")
def sweep(
    request: Request, response: Response, db: Annotated[DbSession, Depends(get_db)]
) -> dict[str, Any]:
    """Remove every file the profile's document no longer references."""

    user = _current(request, db)
    if user is None:
        return _fail(response, 401, "not signed in")
    folder = _root() / str(user.id)
    if not folder.is_dir():
        return {"removed": 0, "freedBytes": 0, "usage": {"files": 0, "bytes": 0}}

    row = db.get(OpenGymState, user.id)
    state = (row.state if row and isinstance(row.state, dict) else None) or {}
    if not state:
        # A document that cannot be read removes nothing: a wrong sweep would delete
        # every picture the profile has.
        return {"removed": 0, "freedBytes": 0, "usage": _usage(folder), "skipped": True}

    text = json.dumps(state)
    referenced = set(re.findall(r"[0-9a-f]{64}", text))
    removed = 0
    freed = 0
    for path in folder.iterdir():
        digest = path.name.split(".")[0]
        if digest in referenced:
            continue
        freed += path.stat().st_size
        path.unlink()
        removed += 1
    return {"removed": removed, "freedBytes": freed, "usage": _usage(folder)}


def _usage(folder: Path) -> dict[str, int]:
    files = 0
    total = 0
    for path in folder.iterdir():
        files += 1
        total += path.stat().st_size
    return {"files": files, "bytes": total}
