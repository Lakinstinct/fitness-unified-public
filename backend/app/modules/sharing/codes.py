"""Invitation codes: how one is made, how what was typed is read, and how it is stored.

Ported from openGym's ``api/trainers/org-store.js`` (``makeCode``,
``normalizeCode``, ``hashCode``). The alphabet drops the characters that are easy
to misread aloud, and the code is printed as ``TR-XXXXX-XXXXX``. What is stored is
``sha256('trainer-code:' + normalized)``, so a working invitation cannot be read
out of the database.
"""

from __future__ import annotations

import hashlib
import re
import secrets

# No 0/O, 1/I/L, U/V: a code gets read out over a phone.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 10
_PREFIX = re.compile(r"^(TR|GY)(?=[A-Z0-9]{10}$)")


def make_code(prefix: str = "TR") -> str:
    body = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    return f"{prefix}-{body[:5]}-{body[5:]}"


def normalize_code(typed: object) -> str | None:
    """What was typed, the way it was printed: case, spaces, dashes and the TR/GY
    prefix do not matter. Anything that is not ten characters is not a code."""

    text = re.sub(r"[^A-Z0-9]", "", str(typed or "").upper())
    text = _PREFIX.sub("", text)
    return text if len(text) == CODE_LENGTH else None


def code_hash(normalized: str) -> str:
    return hashlib.sha256(f"trainer-code:{normalized}".encode()).hexdigest()


def new_id(prefix: str) -> str:
    """A short opaque id in openGym's style: 'gr_', 'k_', 'c_', 'l_'."""

    return prefix + secrets.token_urlsafe(9)
