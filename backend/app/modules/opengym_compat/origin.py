"""Where a copied routine or exercise came from (openGym's ``api/origin.js``).

A routine a trainer assigns carries this, and it travels with the copy into the member's
own document: who it came from, which of their routines, at what version, when, and which
server. ``by`` is a snapshot taken when the copy is made and never looked up again, so a
copy keeps saying where it came from even if the trainer later renames themselves.
"""

from __future__ import annotations

import re
from typing import Any

KINDS = frozenset({"trainer", "library"})
CONTROL = re.compile(r"[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]")
SERVER = re.compile(r"^https?://[^\s/]+", re.I)


def _text(value: Any, limit: int) -> str:
    return CONTROL.sub("", value)[:limit] if isinstance(value, str) else ""


def clean_origin(raw: Any) -> dict[str, Any] | None:
    """The origin a request may carry, checked; None when it is not one."""

    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return None
    identifier = _text(raw.get("id"), 64)
    if not identifier:
        return None
    out: dict[str, Any] = {
        "kind": raw["kind"],
        "id": identifier,
        "by": _text(raw.get("by"), 60),
        "at": int(raw["at"]) if isinstance(raw.get("at"), (int, float)) and raw["at"] > 0 else 0,
    }
    source_id = _text(raw.get("sourceId"), 64)
    if source_id:
        out["sourceId"] = source_id
    version = raw.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version > 0:
        out["version"] = version
    server = _text(raw.get("server"), 200)
    if SERVER.match(server):
        out["server"] = server
    return out


def origin_for(*, kind: str, identifier: str, source_id: str | None = None, version: int | None = None, by: str = "", server: str | None = None, now: int) -> dict[str, Any] | None:
    """The origin a copy gets when it is made: ``by`` and ``at`` are frozen here."""

    return clean_origin(
        {
            "kind": kind,
            "id": identifier,
            "sourceId": source_id,
            "version": version,
            "by": by,
            "server": server,
            "at": now,
        }
    )
