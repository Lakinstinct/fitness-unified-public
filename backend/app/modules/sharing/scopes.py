"""What a member can share with a trainer or a gym lead, and how far.

A straight port of openGym's ``api/trainers/scopes.js`` (and the hand copy in its
``frontend/src/lib/sharing-scopes.js``, which that project keeps in step with a
parity test). The port is deliberate: the same category ids, the same levels, the
same defaults and the same clamping rules, so a scope the app shows is a scope the
server agrees with, and the consent text a member read is the one recorded.

Levels are ordered and each includes the ones before it:

    off -> view -> suggest -> apply

``max`` is the highest level a category can ever reach. Photos, notes, metrics and
nutrition are read only: a trainer never uploads a member's photos or writes their
notes.
"""

from __future__ import annotations

from typing import Any

LEVELS = ["off", "view", "suggest", "apply"]

CATEGORIES: list[dict[str, str]] = [
    {"id": "metrics", "max": "view"},
    {"id": "workouts", "max": "apply"},
    {"id": "plans", "max": "apply"},
    {"id": "bodyweight", "max": "apply"},
    {"id": "measurements", "max": "apply"},
    {"id": "photos", "max": "view"},
    {"id": "notes", "max": "view"},
    {"id": "nutrition", "max": "view"},
]
CATEGORY_IDS = [c["id"] for c in CATEGORIES]
MAX = {c["id"]: c["max"] for c in CATEGORIES}

# What the consent screen starts with. The member sees and can change all of it.
TRAINER_DEFAULTS = {
    "metrics": "view",
    "workouts": "view",
    "plans": "suggest",
    "bodyweight": "view",
    "measurements": "off",
    "photos": "off",
    "notes": "off",
    "nutrition": "off",
}


def rank(level: str | None) -> int:
    """How far a level reaches. An unknown level reaches nothing."""

    try:
        return max(0, LEVELS.index(level or ""))
    except ValueError:
        return 0


def clean_scopes(given: Any, cap: str = "apply") -> dict[str, str]:
    """Every category present, unknown keys dropped, each level capped at what the
    category allows and at ``cap`` (a gym lead row never goes past view)."""

    out: dict[str, str] = {}
    for category_id in CATEGORY_IDS:
        want = given.get(category_id) if isinstance(given, dict) else None
        level = want if want in LEVELS else "off"
        top = min(rank(MAX[category_id]), rank(cap))
        out[category_id] = LEVELS[min(rank(level), top)]
    return out


LEAD_MODES = ["row", "mirror", "none"]


def lead_mode_of(value: Any) -> str:
    return value if value in LEAD_MODES else "row"


def lead_scopes(mode: str, trainer_scopes: Any, picked: Any) -> dict[str, str]:
    """The lead's scopes for a member, from the trainer scopes and what the member
    picked for the lead row."""

    if mode == "none":
        return clean_scopes({}, "view")
    # ``None`` means "no trainer scopes yet"; an empty map is a map with nothing in it,
    # and it clamps everything to off. That is what upstream's truthiness does, and the
    # difference matters: an empty map must not fall back to the defaults.
    if trainer_scopes is None:
        return clean_scopes(TRAINER_DEFAULTS if picked is None else picked, "view")
    from_trainer = clean_scopes(trainer_scopes, "view")
    if mode == "mirror":
        return from_trainer
    if picked is None:
        return from_trainer
    mine = clean_scopes(picked, "view")
    return {
        category_id: LEVELS[min(rank(mine[category_id]), rank(from_trainer[category_id]))]
        for category_id in CATEGORY_IDS
    }


def shares_nothing(scopes: Any) -> bool:
    return all(rank((scopes or {}).get(category_id)) == 0 for category_id in CATEGORY_IDS)
