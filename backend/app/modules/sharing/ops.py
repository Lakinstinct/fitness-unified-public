"""A trainer's writes into a member's profile: a small whitelist of patch operations.

A port of openGym's ``api/trainers/ops.js`` (AGPL-3.0). The shape is upstream's and it is
worth keeping exactly: a trainer never sends a document, only operations, and the server
applies them to the member's own copy. Every operation reports what it did, its inverse, and
which entries it touched, so the member can undo it and the member's devices merge the change
as if it were made on a second device.

    clean_ops(raw)                     the ops a request may carry, checked, or an OpError
    apply_ops(state, ops, by=, t=)     applies them to ``state`` (mutated); one record per op
    apply_restores(state, restores)    puts entries back the way an inverse says (the undo)
    fingerprint_of(state, touched)     what the touched entries look like now, for "changed since"

Every entry a trainer writes carries ``_by: {kind: 'trainer', id, name, at}``, which syncs as an
ordinary field, and is stamped through ``stamps.stamp_entry`` so the member's next push merges
it rather than reverting it.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from app.modules.opengym_compat.origin import clean_origin
from app.modules.opengym_compat.stamps import (
    DEL_LISTS,
    DEL_TIME,
    STAMP_T,
    cap_stamps,
    clone,
    is_map,
    stamp_entry,
)

# The category each op needs (sharing/scopes.py); the caller checks it for every op on its own.
OP_CATEGORY = {
    "routine.put": "plans",
    "routine.remove": "plans",
    "week.set": "plans",
    "bodyweight.put": "bodyweight",
    "measurement.put": "measurements",
    "workout.add": "workouts",
    "workout.edit": "workouts",
    # Only the server makes these two, as part of assigning a routine: a trainer's custom
    # exercises the routine needs, and the routine put on a weekday. Never from a request body.
    "custom.put": "plans",
    "week.add": "plans",
}
INTERNAL = frozenset({"custom.put", "week.add"})
MAX_OPS = 20

# Built-in measurement fields (the client's lib/measurements.js MEASUREMENT_KEYS), in cm or %.
MEASUREMENT_KEYS = (
    "neck", "shoulders", "chest", "waist", "hips", "abdomen", "upperArmLeft", "upperArmRight",
    "forearmLeft", "forearmRight", "wristLeft", "wristRight", "thighLeft", "thighRight",
    "calfLeft", "calfRight", "ankleLeft", "ankleRight", "bodyFat",
)

# Fields of a routine or a custom exercise that point at media, which never travel to another
# profile: a member cannot show a trainer's video and the file is not theirs to serve.
MEDIA_KEY = re.compile(r"photo|video|media|img|image|gif|sound|audio|avatar", re.I)
ID_OK = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WORKOUT_ID = re.compile(r"^\d{4}-\d{2}-\d{2}\|\d{1,16}$")
CONTROL = re.compile(r"[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]")


class OpError(Exception):
    """A refusal with the status and code the route answers with."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


def _bad(message: str) -> OpError:
    return OpError(400, "bad-op", message)


def _text(value: Any, limit: int) -> str:
    return CONTROL.sub("", value).strip()[:limit] if isinstance(value, str) else ""


def _id_ok(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 0
    return isinstance(value, str) and bool(ID_OK.match(value))


def _finite(value: Any, low: float, high: float) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return number == number and low <= number <= high


def _is_iso(value: Any) -> bool:
    return isinstance(value, str) and bool(ISO.match(value)) and value[5:7] not in ("00", "13") and value[8:10] not in ("00", "32")


def _no_media(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if not MEDIA_KEY.search(k) and k not in ("_f", "_u", "_ts")}


def _size(value: Any) -> int:
    return len(json.dumps(value, default=str))


def _clean_routine(raw: Any) -> dict[str, Any]:
    if not is_map(raw):
        raise _bad("routine must be an object")
    name = _text(raw.get("name"), 80)
    if not name:
        raise _bad("a routine needs a name")
    exercises = raw.get("ex")
    if not isinstance(exercises, list) or len(exercises) > 80:
        raise _bad("routine.ex must be a list of at most 80")
    cleaned = []
    for entry in exercises:
        if not is_map(entry) or not _id_ok(entry.get("id")):
            raise _bad("every exercise needs an id")
        one = _no_media(entry)
        if _size(one) > 4000:
            raise _bad("an exercise is too big")
        cleaned.append(one)
    out = {**_no_media(raw), "name": name, "ex": cleaned}
    for key in ("id", "_by", "origin"):
        out.pop(key, None)
    if _size(out) > 60000:
        raise _bad("that routine is too big")
    return out


def _clean_workout(raw: Any) -> dict[str, Any]:
    if not is_map(raw) or not _is_iso(raw.get("d")):
        raise _bad("a workout needs a date")
    entries = raw.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 40:
        raise _bad("a workout needs 1 to 40 exercises")
    cleaned = []
    for entry in entries:
        if not is_map(entry) or not _id_ok(entry.get("id")) or not isinstance(entry.get("sets"), list) or len(entry["sets"]) > 30:
            raise _bad("every exercise needs an id and its sets")
        sets = []
        for one in entry["sets"]:
            if not is_map(one) or not _finite(one.get("w", 0), 0, 2000) or not _finite(one.get("r", 0), 0, 1000):
                raise _bad("a set is a weight and reps")
            sets.append({"w": round(float(one.get("w", 0)), 3), "r": int(round(float(one.get("r", 0)))), "done": one.get("done") is not False})
        cleaned.append({"id": entry["id"], "sets": sets})
    start = int(raw["start"]) if _finite(raw.get("start"), 1, 9e15) else 0
    end = int(raw["end"]) if _finite(raw.get("end"), start, 9e15) else start
    return {
        "d": raw["d"],
        "name": _text(raw.get("name"), 80) or "Workout",
        "start": start,
        "end": end,
        "entries": cleaned,
        "prs": [],
        "routineIds": [],
        "routineId": None,
    }


def clean_ops(raw: Any) -> list[dict[str, Any]]:
    """The ops of one request, checked and cleaned. Unknown ops and fields never get through."""

    if not isinstance(raw, list) or not raw:
        raise _bad("ops must be a non-empty list")
    if len(raw) > MAX_OPS:
        raise _bad(f"at most {MAX_OPS} ops at a time")
    out: list[dict[str, Any]] = []
    for op in raw:
        if not is_map(op) or op.get("op") not in OP_CATEGORY or op.get("op") in INTERNAL:
            raise _bad("unknown op")
        kind = op["op"]
        if kind == "routine.put":
            one: dict[str, Any] = {"op": kind, "routine": _clean_routine(op.get("routine"))}
            if op.get("id") is not None:
                if not _id_ok(op["id"]):
                    raise _bad("bad routine id")
                one["id"] = op["id"]
            # A trainer may only say a routine came from a trainer; apply_ops makes it theirs.
            origin = clean_origin(op.get("origin"))
            if origin and origin.get("kind") == "trainer":
                one["origin"] = origin
            out.append(one)
        elif kind == "routine.remove":
            if not _id_ok(op.get("id")):
                raise _bad("bad routine id")
            out.append({"op": kind, "id": op["id"]})
        elif kind == "week.set":
            try:
                day = int(op.get("day"))
            except (TypeError, ValueError):
                raise _bad("day is 0 (Sunday) to 6") from None
            if not 0 <= day <= 6 or isinstance(op.get("day"), bool):
                raise _bad("day is 0 (Sunday) to 6")
            ids = [] if op.get("ids") is None else list(op["ids"]) if isinstance(op["ids"], list) else [op["ids"]]
            if len(ids) > 4 or not all(_id_ok(one_id) for one_id in ids):
                raise _bad("ids are up to 4 routine ids")
            out.append({"op": kind, "day": day, "ids": ids})
        elif kind == "bodyweight.put":
            if not _is_iso(op.get("d")) or not _finite(op.get("w"), 1, 1000):
                raise _bad("a weigh-in is a date and a weight")
            out.append({"op": kind, "d": op["d"], "w": round(float(op["w"]), 2)})
        elif kind == "measurement.put":
            if not _is_iso(op.get("d")) or not is_map(op.get("values")):
                raise _bad("a check-in is a date and values")
            values: dict[str, float] = {}
            for key, value in op["values"].items():
                if key not in MEASUREMENT_KEYS:
                    raise _bad("unknown measurement " + str(key))
                if not _finite(value, 0, 1000):
                    raise _bad("a measurement is a number")
                values[key] = round(float(value), 2)
            if not values:
                raise _bad("nothing measured")
            out.append({"op": kind, "d": op["d"], "values": values})
        elif kind == "workout.add":
            out.append({"op": kind, "workout": _clean_workout(op.get("workout"))})
        elif kind == "workout.edit":
            one_id = op.get("id")
            if not (_id_ok(one_id) or (isinstance(one_id, str) and WORKOUT_ID.match(one_id))):
                raise _bad("bad workout id")
            sets = op.get("sets") or []
            if not isinstance(sets, list) or len(sets) > 200:
                raise _bad("sets are at most 200 changes")
            changes = []
            for change in sets:
                if (
                    not is_map(change)
                    or not isinstance(change.get("e"), int)
                    or not isinstance(change.get("s"), int)
                    or change["e"] < 0
                    or change["s"] < 0
                    or not _id_ok(change.get("ex"))
                ):
                    raise _bad("a set change names its exercise and position")
                if change.get("side") not in (None, "L", "R"):
                    raise _bad("side is L or R")
                if change.get("w") is not None and not _finite(change["w"], 0, 2000):
                    raise _bad("a weight is 0 to 2000")
                if change.get("r") is not None and not _finite(change["r"], 0, 1000):
                    raise _bad("reps are 0 to 1000")
                if change.get("w") is None and change.get("r") is None and change.get("done") is None:
                    raise _bad("a set change changes something")
                cleaned = {"e": change["e"], "s": change["s"], "ex": change["ex"]}
                if change.get("side"):
                    cleaned["side"] = change["side"]
                if change.get("w") is not None:
                    cleaned["w"] = round(float(change["w"]), 3)
                if change.get("r") is not None:
                    cleaned["r"] = int(round(float(change["r"])))
                if change.get("done") is not None:
                    cleaned["done"] = bool(change["done"])
                changes.append(cleaned)
            name = None if op.get("name") is None else _text(op.get("name"), 80)
            if not changes and not name:
                raise _bad("nothing to correct")
            out.append({"op": kind, "id": one_id, **({"name": name} if name else {}), "sets": changes})
        else:  # pragma: no cover - OP_CATEGORY has no other op
            raise _bad("unknown op")
    return out


# ---------------------------------------------------------------- applying

LIST_KEY: dict[str, Callable[[dict[str, Any]], str]] = {
    "customEx": lambda x: str(x.get("id")),
    "routines": lambda x: str(x.get("id")),
    "bodyweight": lambda e: str(e.get("d")),
    "measurements": lambda e: str(e.get("d")),
    "workouts": lambda w: str(w["id"]) if w.get("id") is not None else f"{w.get('d')}|{w.get('start')}",
}


def _list(state: dict[str, Any], name: str) -> list[Any]:
    if not isinstance(state.get(name), list):
        state[name] = []
    return state[name]


def _find(state: dict[str, Any], name: str, key: Any) -> int:
    for i, entry in enumerate(_list(state, name)):
        if is_map(entry) and LIST_KEY[name](entry) == str(key):
            return i
    return -1


def _note_deleted(state: dict[str, Any], name: str, key: Any, t: int) -> None:
    if not is_map(state.get("deleted")):
        state["deleted"] = {}
    record = state["deleted"].get(name)
    if not is_map(record):
        record = state["deleted"][name] = {}
    record[str(key)] = t
    cap_stamps(record)


def _note_edited(state: dict[str, Any], key: str, t: int) -> None:
    if not is_map(state.get("edited")):
        state["edited"] = {}
    state["edited"][key] = t


def _put_entry(state: dict[str, Any], name: str, key: Any, value: Any, t: int) -> None:
    """Puts ``value`` in place of the entry ``key`` of list ``name`` (None takes it out)."""

    i = _find(state, name, key)
    old = state[name][i] if i >= 0 else None
    if value is None:
        if i < 0:
            return
        entry = state[name].pop(i)
        moment = DEL_TIME[name](entry) if name in DEL_TIME else t
        _note_deleted(state, name, key, moment)
        return
    entry = clone(value)
    if name in STAMP_T:
        entry["t"] = t
    elif old is not None:
        stamp_entry(old, entry, t)
    else:
        entry["_ts"] = t
    if i >= 0:
        state[name][i] = entry
    else:
        state[name].append(entry)
    if name in ("bodyweight", "measurements"):
        state[name].sort(key=lambda row: str(row.get("d") or ""))


def _set_week(state: dict[str, Any], day: Any, value: Any, t: int) -> None:
    if not is_map(state.get("week")):
        state["week"] = {}
    if value is None or (isinstance(value, list) and not value):
        state["week"].pop(str(day), None)
    else:
        state["week"][str(day)] = value
    _note_edited(state, f"week.{day}", t)


def _snapshot(state: dict[str, Any], name: str, key: Any) -> Any:
    i = _find(state, name, key)
    return clone(state[name][i]) if i >= 0 else None


def _new_id(prefix: str, rand: Callable[[int], bytes]) -> str:
    return prefix + rand(6).hex()


def apply_ops(
    state: dict[str, Any],
    ops: list[dict[str, Any]],
    *,
    by: dict[str, Any] | None = None,
    t: int,
    rand: Callable[[int], bytes] | None = None,
    copy_for: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Applies ``ops`` to ``state``, labelled ``by``; one record per op with its inverse.

    ``copy_for(op)`` may give a ``routine.put`` its copy of a trainer's own routine (assign).
    """

    rand = rand or (lambda n: __import__("os").urandom(n))
    label = {"kind": "trainer", "id": str(by["id"]), "name": str(by.get("name") or "")[:60], "at": t} if by else None
    out: list[dict[str, Any]] = []
    last_routine: Any = None
    for op in ops:
        kind = op["op"]
        rec: dict[str, Any] = {"op": kind, "cat": OP_CATEGORY[kind], "inverse": [], "touched": []}
        if kind == "routine.put":
            body = clone(op["routine"])
            if copy_for is not None:
                body = {**body, **copy_for(op)}
            one_id = op.get("id")
            # The origin is the request's, not the routine body's: clean_ops keeps it at the
            # op level so a routine body cannot smuggle in a claim about where it came from.
            origin = op.get("origin")
            if origin and by:
                origin = {**origin, "id": str(by["id"]), "by": label["name"] if label else None}
            if one_id is None and is_map(origin) and origin.get("sourceId"):
                for routine in _list(state, "routines"):
                    if (
                        is_map(routine)
                        and is_map(routine.get("origin"))
                        and routine["origin"].get("kind") == "trainer"
                        and routine["origin"].get("id") == origin.get("id")
                        and routine["origin"].get("sourceId") == origin.get("sourceId")
                    ):
                        one_id = routine.get("id")
                        break
            if one_id is not None and _find(state, "routines", one_id) < 0:
                raise OpError(404, "no-routine", "no such routine")
            if one_id is None:
                one_id = _new_id("tr_", rand)
            before = _snapshot(state, "routines", one_id)
            value = {**(before or {}), **body, "id": one_id, **({"origin": origin} if origin else {}), **({"_by": label} if label else {})}
            for meta in ("_ts", "_f", "_u"):
                value.pop(meta, None)
            rec["inverse"].append({"list": "routines", "key": one_id, "value": before})
            _put_entry(state, "routines", one_id, value, t)
            rec["summary"] = {"kind": kind, "name": value.get("name"), "isNew": before is None, "id": one_id}
            rec["touched"].append({"list": "routines", "key": one_id})
            last_routine = one_id
        elif kind == "routine.remove":
            before = _snapshot(state, "routines", op["id"])
            if not before:
                raise OpError(404, "no-routine", "no such routine")
            rec["inverse"].append({"list": "routines", "key": op["id"], "value": before})
            for day, value in list((state.get("week") or {}).items()):
                ids = list(value) if isinstance(value, list) else ([value] if value else [])
                if op["id"] not in ids:
                    continue
                rec["inverse"].append({"list": "week", "key": day, "value": clone(value)})
                _set_week(state, day, [x for x in ids if x != op["id"]], t)
            _put_entry(state, "routines", op["id"], None, t)
            rec["summary"] = {"kind": kind, "name": before.get("name"), "id": op["id"]}
            rec["touched"].append({"list": "routines", "key": op["id"]})
        elif kind == "week.set":
            known = {str(routine.get("id")) for routine in _list(state, "routines") if is_map(routine)}
            if not all(str(one_id) in known for one_id in op["ids"]):
                raise OpError(404, "no-routine", "no such routine")
            before = clone(state["week"].get(str(op["day"]))) if is_map(state.get("week")) and state["week"].get(str(op["day"])) is not None else None
            rec["inverse"].append({"list": "week", "key": str(op["day"]), "value": before})
            _set_week(state, op["day"], op["ids"] or None, t)
            names = [
                str(routine.get("name"))
                for routine in _list(state, "routines")
                if is_map(routine) and str(routine.get("id")) in {str(x) for x in op["ids"]}
            ]
            rec["summary"] = {"kind": kind, "day": op["day"], "name": ", ".join(names)}
            rec["touched"].append({"list": "week", "key": str(op["day"])})
        elif kind == "week.add":
            if last_routine is None:
                raise _bad("week.add follows a routine.put")
            before = clone(state["week"].get(str(op["day"]))) if is_map(state.get("week")) and state["week"].get(str(op["day"])) is not None else None
            ids = [x for x in (before or []) if x != last_routine]
            rec["inverse"].append({"list": "week", "key": str(op["day"]), "value": before})
            _set_week(state, op["day"], [*ids, last_routine][-4:], t)
            name = next(
                (str(r.get("name")) for r in _list(state, "routines") if is_map(r) and str(r.get("id")) == str(last_routine)),
                "",
            )
            rec["summary"] = {"kind": kind, "day": op["day"], "name": name}
            rec["touched"].append({"list": "week", "key": str(op["day"])})
        elif kind == "custom.put":
            exercise = op["exercise"]
            if _find(state, "customEx", exercise["id"]) >= 0:
                rec["summary"] = {"kind": kind, "name": exercise.get("name"), "kept": True}
            else:
                rec["inverse"].append({"list": "customEx", "key": exercise["id"], "value": None})
                _put_entry(state, "customEx", exercise["id"], {**_no_media(exercise), **({"_by": label} if label else {})}, t)
                rec["summary"] = {"kind": kind, "name": exercise.get("name")}
                rec["touched"].append({"list": "customEx", "key": exercise["id"]})
        elif kind == "bodyweight.put":
            before = _snapshot(state, "bodyweight", op["d"])
            rec["inverse"].append({"list": "bodyweight", "key": op["d"], "value": before})
            _put_entry(state, "bodyweight", op["d"], {**(before or {}), "d": op["d"], "w": op["w"], **({"_by": label} if label else {})}, t)
            rec["summary"] = {"kind": kind, "d": op["d"], "w": op["w"]}
            rec["touched"].append({"list": "bodyweight", "key": op["d"]})
        elif kind == "measurement.put":
            before = _snapshot(state, "measurements", op["d"])
            rec["inverse"].append({"list": "measurements", "key": op["d"], "value": before})
            _put_entry(state, "measurements", op["d"], {**(before or {}), "d": op["d"], **op["values"], **({"_by": label} if label else {})}, t)
            rec["summary"] = {"kind": kind, "d": op["d"], "n": len(op["values"])}
            rec["touched"].append({"list": "measurements", "key": op["d"]})
        elif kind == "workout.edit":
            before = _snapshot(state, "workouts", op["id"])
            if not before:
                raise OpError(404, "no-workout", "no such workout")
            workout = clone(before)
            entries = [entry for entry in (workout.get("entries") or []) if is_map(entry)]
            for change in op["sets"]:
                entry = entries[change["e"]] if change["e"] < len(entries) else None
                sets = [one for one in (entry.get("sets") or []) if is_map(one)] if entry else []
                target = sets[change["s"]] if change["s"] < len(sets) else None
                if not entry or str(entry.get("id")) != str(change["ex"]) or target is None:
                    raise OpError(409, "changed-since", "that workout changed since you looked")
                if is_map(target.get("sides")):
                    target = target["sides"].get(change["side"]) if change.get("side") else None
                elif change.get("side"):
                    target = None
                if not is_map(target):
                    raise OpError(409, "changed-since", "that workout changed since you looked")
                if change.get("w") is not None:
                    target["w"] = change["w"]
                if change.get("r") is not None:
                    target["r"] = change["r"]
                if change.get("done") is not None:
                    target["done"] = change["done"]
            if op.get("name"):
                workout["name"] = op["name"]
            if label:
                workout["_edit"] = label
            rec["inverse"].append({"list": "workouts", "key": op["id"], "value": before})
            _put_entry(state, "workouts", op["id"], workout, t)
            rec["summary"] = {"kind": kind, "d": workout.get("d"), "name": workout.get("name"), "n": len(op["sets"])}
            rec["touched"].append({"list": "workouts", "key": op["id"]})
        elif kind == "workout.add":
            one_id = _new_id("tw_", rand)
            workout = {**op["workout"], "id": one_id, **({"_by": label} if label else {})}
            rec["inverse"].append({"list": "workouts", "key": one_id, "value": None})
            _put_entry(state, "workouts", one_id, workout, t)
            rec["summary"] = {"kind": kind, "d": workout.get("d"), "name": workout.get("name")}
            rec["touched"].append({"list": "workouts", "key": one_id})
        out.append(rec)
    return out


def fingerprint_of(state: dict[str, Any], touched: list[dict[str, Any]]) -> dict[str, str]:
    """What the touched entries look like now, ignoring stamps and labels: "changed since"."""

    out: dict[str, str] = {}
    for one in touched:
        name, key = one["list"], one["key"]
        if name == "week":
            value = (state.get("week") or {}).get(str(key)) if is_map(state.get("week")) else None
        else:
            value = _snapshot(state, name, key)
        plain = value
        if is_map(value):
            plain = {k: v for k, v in value.items() if k not in ("_ts", "_f", "_u", "t")}
        digest = hashlib.sha256(json.dumps(plain, sort_keys=True, default=str).encode()).hexdigest()
        out[f"{name}|{key}"] = digest[:16]
    return out


def apply_restores(state: dict[str, Any], restores: list[dict[str, Any]], *, t: int) -> None:
    """The member's undo: every restore of an inverse, newest first, stamped at ``t`` so it wins."""

    for restore in reversed(restores):
        name, key = restore["list"], restore["key"]
        if name == "week":
            _set_week(state, key, restore.get("value"), t)
        elif name in LIST_KEY:
            _put_entry(state, name, key, restore.get("value"), t)


def custom_copy(exercise: dict[str, Any]) -> dict[str, Any]:
    """A trainer's own custom exercise as it travels with an assigned routine: no media, no stamps."""

    return _no_media(exercise)


def routine_copy(routine: dict[str, Any]) -> dict[str, Any]:
    """A trainer's own routine as it travels to a member: the cleaning a routine.put gets."""

    return _clean_routine(routine)


__all__ = [
    "INTERNAL",
    "MAX_OPS",
    "MEASUREMENT_KEYS",
    "OP_CATEGORY",
    "OpError",
    "apply_ops",
    "apply_restores",
    "clean_ops",
    "custom_copy",
    "fingerprint_of",
    "routine_copy",
]

_ = DEL_LISTS  # re-exported for the routes that note deletions
