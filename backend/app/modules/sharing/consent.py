"""Versioned consent texts, and the one record format every kind writes.

Ported from openGym's ``api/consent.js``. The English text is the canonical one:
the app shows its translation, and the record says which version and hash of the
canonical text was agreed to, plus the language it was read in. Bump ``v`` whenever
a text changes in meaning; old records keep the version they were given.
"""

from __future__ import annotations

import hashlib
from typing import Any

CONSENT_TEXTS: dict[str, dict[str, Any]] = {
    "trainer": {
        "v": 1,
        "text": (
            "You are letting this trainer see the categories marked here, and change the ones "
            "marked suggest or apply. If the trainer works for a gym, its gym lead sees the "
            "categories in the gym lead row, never more than view. You can change this or "
            "disconnect any time, and it stops working the moment you do. Every look and every "
            "change is written to your sharing log, which only you can read."
        ),
    },
    "lead": {
        "v": 1,
        "text": (
            "You are joining this gym. Its gym lead sees your name and the categories you mark "
            "here, never more than view. You can change this or leave the gym any time, and it "
            "stops working the moment you do."
        ),
    },
    "library": {
        "v": 1,
        "text": (
            "This is public to everyone on this server: everyone with an account here can see it, "
            "try it and copy it. Your name and the date go with it, always. Only share what is "
            "yours: something you made, recorded or have the right to pass on. The exercise "
            "pictures and animations of the built-in library are licensed and can never be "
            "shared. You can stop sharing any time; copies people already took stay with them."
        ),
    },
}
CONSENT_KINDS = list(CONSENT_TEXTS)


def consent_hash(kind: str, version: int, text: str) -> str:
    return hashlib.sha256(f"{kind}\n{version}\n{text}".encode()).hexdigest()


def current_consent(kind: str) -> dict[str, Any] | None:
    """What the app needs to show and later prove a consent: kind, version, hash, text."""

    entry = CONSENT_TEXTS.get(kind)
    if not entry:
        return None
    return {
        "kind": kind,
        "v": entry["v"],
        "hash": consent_hash(kind, entry["v"], entry["text"]),
        "text": entry["text"],
    }


def consent_current(kind: str, given: Any) -> bool:
    """Whether what the client says it showed is the current text. Anything else is a
    409 for the caller, with the current text, so the app can show it again."""

    current = current_consent(kind)
    return bool(
        current
        and isinstance(given, dict)
        and given.get("v") == current["v"]
        and given.get("hash") == current["hash"]
    )


def language_of(value: Any) -> str:
    """A language tag, or ``en``. The record keeps the language it was read in."""

    if isinstance(value, str) and 2 <= len(value) <= 24:
        head, _, rest = value.partition("-")
        if head.isalpha() and head.islower() and 2 <= len(head) <= 3:
            if not rest or (rest.replace("-", "").isalnum() and 2 <= len(rest) <= 12):
                return value
    return "en"
