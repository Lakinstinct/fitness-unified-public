"""The client's own stamps, ported, so a server-side write merges instead of overwriting.

openGym's client merges two copies of a profile per field: every entry carries ``_ts`` (when
it last changed), ``_f`` (per field, when that field last changed) and ``_u`` (an undo's
markers), and the whole document carries ``edited`` and ``deleted`` records. A write made
here - a trainer's change, a server-side edit - has to carry the same stamps, or the
member's own device would see a copy older than its own and put its version back.

The port is of ``api/sync-stamps.js`` (``stampEntry``, ``DEL_TIME``, ``ENTRY_META``) and
``api/trainers/ops.js``'s use of it, kept to what a write needs. The rules:

* ``stamp_entry(old, x, now)`` stamps ``x`` as an edit of ``old``: ``_ts`` now, and ``_f``
  now for each field whose value differs from ``old`` (or is new, or is gone). Meta fields
  never count as changes.
* A weigh-in or a check-in carries its edit time as ``t`` instead of ``_ts``/``_f``
  (``DEL_TIME``), because those two lists are one row per day.
* Deleting an entry is recorded in ``deleted[list][key] = time``; a change to a map entry
  (a weekday of the week plan) in ``edited['week.3'] = time``.
"""

from __future__ import annotations

import copy
import json
from typing import Any

# The fields that describe an entry rather than being one of its values.
ENTRY_META = frozenset({"id", "_ts", "_f", "_u"})

# Lists whose entries are keyed, for ``deleted``.
DEL_LISTS = {
    "workouts": lambda w: str(w.get("id")) if isinstance(w, dict) and w.get("id") is not None else f"{w.get('d')}|{w.get('start')}",
    "routines": lambda x: str(x.get("id")),
    "customEx": lambda x: str(x.get("id")),
    "bodyweight": lambda e: str(e.get("d")),
    "measurements": lambda e: str(e.get("d")),
}

# The stamp a deletion carries for each list: the entry's own time, never now, so a device
# that still has an older copy does not resurrect it.
DEL_TIME = {
    "workouts": lambda w: _num(w.get("_ts")) or _num(w.get("end")) or _num(w.get("start")),
    "routines": lambda x: _num(x.get("_ts")),
    "customEx": lambda x: _num(x.get("_ts")),
    "bodyweight": lambda e: _num(e.get("t")),
    "measurements": lambda e: _num(e.get("t")),
}

# Weigh-ins and check-ins: one row per day, carrying its edit time as ``t``.
STAMP_T = frozenset({"bodyweight", "measurements"})

DELETED_MAX = 5000


def _num(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def clone(value: Any) -> Any:
    return copy.deepcopy(value)


def is_map(value: Any) -> bool:
    return isinstance(value, dict)


def same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def _settle_marks(marks: Any, stamps: dict[str, Any], now: int) -> dict[str, Any] | None:
    """An undo's markers: completed with this edit's stamp, or dropped once their field moved on."""

    if not is_map(marks):
        return None
    out: dict[str, Any] = {}
    for key, mark in marks.items():
        if not isinstance(mark, list):
            continue
        at = _num(stamps.get(key))
        if len(mark) == 2 and at == now:
            out[key] = [_num(mark[0]), _num(mark[1]), now]
        elif len(mark) == 3 and at > 0 and _num(mark[2]) == at:
            out[key] = mark
    return out or None


def stamp_entry(old: Any, x: Any, now: int) -> Any:
    """``x`` stamped as an edit of ``old`` at ``now``, per field. Mutates and returns ``x``."""

    if not isinstance(x, dict):
        return x
    x["_ts"] = now
    if not isinstance(old, dict):
        return x
    fields = dict(old.get("_f") or {}) if is_map(old.get("_f")) else {}
    for key in set(old) | set(x):
        if key in ENTRY_META:
            continue
        if (key in old) != (key in x) or not same(old[key], x[key]):
            fields[key] = now
    if fields:
        x["_f"] = fields
    else:
        x.pop("_f", None)
    marks = _settle_marks(x.get("_u"), fields, now)
    if marks:
        x["_u"] = marks
    else:
        x.pop("_u", None)
    return x


def highest_stamp(state: dict[str, Any] | None) -> int:
    """The latest stamp a document carries: what a write has to be newer than."""

    if not isinstance(state, dict):
        return 0
    top = 0

    def see(value: Any) -> None:
        nonlocal top
        n = abs(_num(value))
        if n > top:
            top = n

    see(state.get("_ts"))
    see((state.get("unitSet") or {}).get("at") if isinstance(state.get("unitSet"), dict) else 0)
    see(state.get("resetAt"))
    for value in (state.get("edited") or {}).values():
        see(value)
    for record in (state.get("deleted") or {}).values():
        if isinstance(record, dict):
            for value in record.values():
                see(value)
    for name in ("routines", "customEx", "workouts"):
        for entry in state.get(name) or []:
            if not isinstance(entry, dict):
                continue
            see(entry.get("_ts"))
            for value in (entry.get("_f") or {}).values():
                see(value)
    for name in ("bodyweight", "measurements"):
        for entry in state.get(name) or []:
            if isinstance(entry, dict):
                see(entry.get("t"))
    return top


def cap_stamps(record: dict[str, Any]) -> dict[str, Any]:
    """``deleted[list]`` never grows without bound: the oldest stamps go first."""

    if len(record) <= DELETED_MAX:
        return record
    for key in sorted(record, key=lambda k: abs(_num(record[k])))[: len(record) - DELETED_MAX]:
        del record[key]
    return record
