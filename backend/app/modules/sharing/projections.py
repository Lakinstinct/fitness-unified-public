"""What a trainer is shown of a member, category by category.

A port of openGym's ``api/trainers/projections.js``. The input is the member's own
profile document (``opengym_states.state``), exactly as openGym's client wrote it,
so a number here is the same number the member sees on their own screen.

The one rule the whole module exists to keep: a category is either shared at a
level or it is not in the answer at all. Nothing here decides that - the levels come
from the member's grant - but every builder is behind an ``on(levels, ...)`` check,
so a category the member did not grant cannot leak in by being added by mistake.

Two things are deliberately not ported, because they need the app's own code rather
than the document: ``dayPlanIds`` (the combined pick of a date, computed in the
frontend's ``lib/day-pick.ts``) and the nutrition service. A date's plan is still
shared; only the extra combined-pick map is left out.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

DAY_MS = 86_400_000


def records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def is_iso(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def on(levels: dict[str, str] | None, category: str) -> bool:
    return bool(levels) and bool(levels.get(category)) and levels[category] != "off"


def text(value: Any, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _ms(iso_day: str) -> int:
    return int(datetime.fromisoformat(iso_day + "T12:00:00+00:00").timestamp() * 1000)


def _iso(moment_ms: float) -> str:
    return datetime.fromtimestamp(moment_ms / 1000, timezone.utc).date().isoformat()


def add_days(day: str, count: int) -> str:
    return _iso(_ms(day) + count * DAY_MS)


def days_between(first: str, second: str) -> int:
    return round((_ms(second) - _ms(first)) / DAY_MS)


def week_of(day: str, state: dict[str, Any]) -> str:
    """The first day of the week this date is in, by the profile's own week start."""

    start = state.get("weekStart") if isinstance(state.get("weekStart"), str) else "mon"
    weekday = date.fromisoformat(day).weekday()  # Monday is 0
    offset = 0 if start == "mon" else 1  # a Sunday-starting profile
    return add_days(day, -((weekday + offset) % 7))


def is_warm(entry: dict[str, Any] | None) -> bool:
    if not entry:
        return False
    return entry.get("phase") == "warmup" or (entry.get("phase") is None and entry.get("warmup") is True)


def _side_volume(side: Any) -> float:
    if isinstance(side, dict) and side.get("done"):
        return num(side.get("w")) * num(side.get("r"))
    return 0.0


def set_volume(entry: dict[str, Any]) -> float:
    if is_warm(entry):
        return 0.0
    sides = entry.get("sides")
    if isinstance(sides, dict):
        return _side_volume(sides.get("L")) + _side_volume(sides.get("R"))
    return num(entry.get("w")) * num(entry.get("r")) if entry.get("done") else 0.0


def set_done(entry: dict[str, Any]) -> int:
    if is_warm(entry):
        return 0
    sides = entry.get("sides")
    if isinstance(sides, dict):
        left = 1 if isinstance(sides.get("L"), dict) and sides["L"].get("done") else 0
        right = 1 if isinstance(sides.get("R"), dict) and sides["R"].get("done") else 0
        return left + right
    return 1 if entry.get("done") else 0


def entries_of(workout: dict[str, Any]) -> list[dict[str, Any]]:
    return [{**entry, "sets": records(entry.get("sets"))} for entry in records(workout.get("entries"))]


def workout_volume(workout: dict[str, Any]) -> int:
    total = 0.0
    for entry in entries_of(workout):
        for one in entry["sets"]:
            total += set_volume(one)
    return round(total)


def workout_sets(workout: dict[str, Any]) -> int:
    return sum(set_done(one) for entry in entries_of(workout) for one in entry["sets"])


def minutes(workout: dict[str, Any]) -> int | None:
    start, end = num(workout.get("start")), num(workout.get("end"))
    return round((end - start) / 60000) if end > start > 0 else None


def e1rm(weight: float, reps: float) -> float:
    if weight <= 0 or reps <= 0:
        return 0.0
    return weight if reps == 1 else weight * (1 + reps / 30)


def dated(state: dict[str, Any]) -> list[dict[str, Any]]:
    """The workouts that carry a date, newest first."""

    rows = [w for w in records(state.get("workouts")) if is_iso(w.get("d"))]
    rows.sort(key=lambda w: (w["d"], num(w.get("start"))), reverse=True)
    return rows


def _excused_on(state: dict[str, Any], day: str) -> bool:
    days = state.get("excused")
    return isinstance(days, dict) and day in days


def streak_weeks(state: dict[str, Any], today: str) -> int:
    """How many weeks in a row the member trained, counting back from this one."""

    trained = {w["d"] for w in records(state.get("workouts")) if is_iso(w.get("d"))}
    week = week_of(today, state)
    run = 0
    for _ in range(260):
        days = [add_days(week, i) for i in range(7)]
        if any(day in trained for day in days):
            run += 1
            week = add_days(week, -7)
            continue
        # The current week is not over yet: a week with nothing in it does not break the run.
        if run == 0 and week == week_of(today, state):
            week = add_days(week, -7)
            continue
        break
    return run


def week_count(state: dict[str, Any], today: str) -> dict[str, int]:
    """Sessions this week against the days the plan has in it.

    ``planned`` is the one number here that is not upstream's: openGym counts a day
    as planned only when its planner resolves a routine for it (``api/queue.js``,
    which brings the queue, pins and the combined pick with it). That module is not
    ported yet, so a day counts as planned when the plan names something for it that
    is not a rest day. It can overcount a day whose routine was deleted; it cannot
    invent a day the member never planned.
    """

    start = week_of(today, state)
    end = add_days(start, 6)
    done = len([w for w in records(state.get("workouts")) if is_iso(w.get("d")) and start <= w["d"] <= end])
    plan = state.get("dayPlan") if isinstance(state.get("dayPlan"), dict) else {}
    planned = 0
    for offset in range(7):
        day = add_days(start, offset)
        if day in plan and plan[day] != "rest":
            planned += 1
    return {"done": done, "planned": planned}


def missed_days(state: dict[str, Any], today: str, days: int = 7) -> list[str]:
    """Planned days that went by without a workout and without an excuse."""

    plan = state.get("dayPlan") if isinstance(state.get("dayPlan"), dict) else {}
    if not plan:
        return []
    done = {w["d"] for w in records(state.get("workouts")) if is_iso(w.get("d"))}
    out: list[str] = []
    for offset in range(1, days + 1):
        day = add_days(today, -offset)
        if day not in plan or day in done or _excused_on(state, day):
            continue
        out.append(day)
    return sorted(out)


def weight_trend(state: dict[str, Any], today: str, days: int = 14) -> dict[str, Any] | None:
    """The newest weight, and how far it moved from the first entry in the window."""

    entries = [e for e in records(state.get("bodyweight")) if is_iso(e.get("d")) and num(e.get("w")) > 0]
    entries.sort(key=lambda e: e["d"])
    if not entries:
        return None
    last = entries[-1]
    earlier = [e for e in entries if e["d"] >= add_days(today, -days) and e["d"] < last["d"]]
    return {
        "last": num(last["w"]),
        "d": last["d"],
        "delta": round((num(last["w"]) - num(earlier[0]["w"])) * 10) / 10 if earlier else None,
        "days": days,
    }


def summarize(
    state: dict[str, Any] | None,
    levels: dict[str, str] | None,
    *,
    today: str,
    inactive_days: int = 7,
    pending: int = 0,
) -> dict[str, Any]:
    """The overview row: is this member training, and how much."""

    out: dict[str, Any] = {
        "shares": [c for c in (levels or {}) if on(levels, c)],
        "flags": [],
    }
    if not isinstance(state, dict):
        return out
    if on(levels, "metrics"):
        rows = dated(state)
        last = rows[0] if rows else None
        out["lastWorkout"] = last["d"] if last else None
        out["streak"] = streak_weeks(state, today)
        out["week"] = week_count(state, today)
        since = add_days(today, -27)
        out["perWeek"] = round(len([w for w in rows if since <= w["d"] <= today]) / 4 * 10) / 10
        missed = missed_days(state, today)
        if missed:
            out["flags"].append({"kind": "missed", "n": len(missed), "days": missed})
        recent = [w for w in rows if w["d"] >= add_days(today, -6) and isinstance(w.get("prs"), list) and w["prs"]]
        prs: list[str] = []
        for workout in recent:
            for one in workout["prs"]:
                if isinstance(one, (str, int, float)) and str(one) not in prs:
                    prs.append(str(one))
        if prs:
            flag: dict[str, Any] = {"kind": "pr", "n": len(prs)}
            if on(levels, "workouts"):
                flag["ex"] = prs[:5]
            out["flags"].append(flag)
        idle = days_between(last["d"], today) if last else None
        if idle is not None and idle >= inactive_days:
            out["flags"].append({"kind": "inactive", "days": idle})
        out["idleDays"] = idle
    if on(levels, "bodyweight"):
        trend = weight_trend(state, today)
        if trend:
            out["weight"] = trend
            if trend.get("delta") is not None and abs(trend["delta"]) >= 1:
                out["flags"].append({"kind": "weight", "delta": trend["delta"], "days": trend["days"]})
    if pending > 0:
        out["flags"].append({"kind": "pending", "n": pending})
    out["unit"] = "lb" if state.get("unit") == "lb" else "kg"
    return out


# ------------------------------------------------------------------- the detail

SET_KEYS = ("w", "r", "done", "phase", "warmup", "rpe", "rir", "t", "dist", "kind")


def clean_set(entry: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in SET_KEYS:
        value = entry.get(key)
        if value is not None and not isinstance(value, (dict, list)):
            out[key] = value
    sides = entry.get("sides")
    if isinstance(sides, dict):
        kept: dict[str, Any] = {}
        for side in ("L", "R"):
            one = sides.get(side)
            if isinstance(one, dict):
                kept[side] = {"w": one.get("w"), "r": one.get("r"), "done": bool(one.get("done"))}
        out["sides"] = kept
    return out


def _by_of(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict) and value.get("kind") == "trainer":
        return {
            "kind": "trainer",
            "id": text(value.get("id"), 64),
            "name": text(value.get("name"), 60),
            "at": num(value.get("at")),
        }
    return None


def clean_workout(workout: dict[str, Any], *, notes: bool = False) -> dict[str, Any]:
    """A workout without media, photos and, unless notes are shared, its notes."""

    entries = []
    for entry in entries_of(workout):
        row: dict[str, Any] = {"id": entry.get("id"), "sets": [clean_set(one) for one in entry["sets"]]}
        if entry.get("topW"):
            row["topW"] = entry["topW"]
        if entry.get("sg"):
            row["sg"] = entry["sg"]
        if notes and isinstance(entry.get("note"), str) and entry["note"]:
            row["note"] = text(entry["note"], 500)
        entries.append(row)
    out: dict[str, Any] = {
        "id": workout.get("id") if workout.get("id") is not None else f"{workout.get('d')}|{workout.get('start')}",
        "d": workout.get("d"),
        "start": int(num(workout.get("start"))) or None,
        "end": int(num(workout.get("end"))) or None,
        "name": text(workout.get("name"), 80),
        "routineId": workout.get("routineId"),
        "entries": entries,
        "prs": [str(one) for one in workout["prs"][:40]] if isinstance(workout.get("prs"), list) else [],
        "volume": workout_volume(workout),
        "sets": workout_sets(workout),
        "mins": minutes(workout),
    }
    if notes and isinstance(workout.get("note"), str) and workout["note"]:
        out["note"] = text(workout["note"], 1000)
    by = _by_of(workout.get("_by"))
    if by:
        out["_by"] = by
    edit = _by_of(workout.get("_edit"))
    if edit:
        out["_edit"] = edit
    return out


ROUTINE_DROP = {"photo", "photos", "media", "video", "img", "sound", "sounds", "_f", "_u"}


def clean_routine(routine: dict[str, Any]) -> dict[str, Any]:
    out = {key: value for key, value in routine.items() if key not in ROUTINE_DROP}
    out["ex"] = [
        {key: value for key, value in entry.items() if key not in ROUTINE_DROP}
        for entry in records(routine.get("ex"))
    ]
    return out


def clean_custom(entry: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": entry.get("id"), "name": text(entry.get("name"), 80)}
    if isinstance(entry.get("muscles"), list):
        out["muscles"] = entry["muscles"][:12]
    if entry.get("equip"):
        out["equip"] = entry["equip"]
    return out


def custom_names(state: dict[str, Any], ids: list[str]) -> list[dict[str, Any]]:
    """Names for the custom exercises a projection mentions, so a trainer sees words."""

    wanted = {str(one) for one in ids}
    return [clean_custom(entry) for entry in records(state.get("customEx")) if str(entry.get("id")) in wanted]


def stats(state: dict[str, Any], levels: dict[str, str] | None, today: str, weeks: int = 8) -> dict[str, Any]:
    """Weekly numbers: sessions, and with workouts shared, volume and the best lifts."""

    rows = dated(state)
    first = week_of(add_days(today, -7 * (weeks - 1)), state)
    out_rows = [{"week": add_days(first, 7 * i), "sessions": 0, "volume": 0} for i in range(weeks)]
    for workout in rows:
        if workout["d"] < first or workout["d"] > today:
            continue
        index = math.floor(days_between(first, week_of(workout["d"], state)) / 7)
        if index < 0 or index >= len(out_rows):
            continue
        out_rows[index]["sessions"] += 1
        if on(levels, "workouts"):
            out_rows[index]["volume"] += workout_volume(workout)
    if not on(levels, "workouts"):
        for row in out_rows:
            row.pop("volume", None)
    out: dict[str, Any] = {"weeks": out_rows}
    if on(levels, "workouts"):
        best: dict[str, dict[str, Any]] = {}
        cut, cut2 = add_days(today, -120), add_days(today, -240)
        for workout in rows:
            if workout["d"] < cut2:
                continue
            for entry in entries_of(workout):
                for one in entry["sets"]:
                    if is_warm(one) or not one.get("done"):
                        continue
                    value = e1rm(num(one.get("w")), num(one.get("r")))
                    if not value:
                        continue
                    key = str(entry.get("id"))
                    row = best.setdefault(key, {"id": entry.get("id"), "now": 0.0, "before": 0.0, "n": 0})
                    if workout["d"] >= cut:
                        row["now"] = max(row["now"], value)
                        row["n"] += 1
                    else:
                        row["before"] = max(row["before"], value)
        lifts = [row for row in best.values() if row["now"] > 0]
        lifts.sort(key=lambda row: row["n"], reverse=True)
        out["lifts"] = [
            {
                "id": row["id"],
                "e1rm": round(row["now"] * 10) / 10,
                "before": round(row["before"] * 10) / 10 if row["before"] else None,
            }
            for row in lifts[:6]
        ]
    return out


# ------------------------------------------------------------ progress photos

HASH = __import__("re").compile(r"^[0-9a-f]{64}$")
STILL = {"image/jpeg", "image/png", "image/webp"}


def _still_ref(media: Any) -> bool:
    return (
        isinstance(media, dict)
        and isinstance(media.get("hash"), str)
        and bool(HASH.match(media["hash"]))
        and media.get("mime") in STILL
    )


def _dims(media: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if num(media.get("width")) > 0:
        out["width"] = int(num(media.get("width")))
    if num(media.get("height")) > 0:
        out["height"] = int(num(media.get("height")))
    return out


def progress_photos(state: dict[str, Any]) -> list[dict[str, Any]]:
    """What the photos category covers: stills filed under a day, and stills on a workout.

    Never a form video, a custom exercise's picture, a sound or the profile picture.
    """

    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(media: dict[str, Any], day: str, extra: dict[str, Any]) -> None:
        if media["hash"] in seen:
            return
        seen.add(media["hash"])
        out.append({"hash": media["hash"], "d": day, **_dims(media), **extra})

    photos = state.get("dayPhotos")
    if isinstance(photos, dict):
        for key, entry in photos.items():
            if isinstance(entry, dict) and is_iso(entry.get("d")) and _still_ref(entry.get("m")) and entry["m"]["hash"] == key:
                add(entry["m"], entry["d"], {})
    for workout in records(state.get("workouts")):
        if not is_iso(workout.get("d")):
            continue
        for media in records(workout.get("media")):
            if _still_ref(media):
                add(media, workout["d"], {"workoutId": str(workout.get("id") or f"{workout['d']}|{workout.get('start')}")})
    out.sort(key=lambda row: row["d"])
    return out


def project(
    state: dict[str, Any] | None,
    levels: dict[str, str] | None,
    *,
    today: str,
    before: str | None = None,
    limit: int = 20,
    nutrition: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The member detail. Every key is one category; ``shared`` lists them."""

    out: dict[str, Any] = {
        "shared": [c for c in (levels or {}) if on(levels, c)],
        "unit": "lb" if isinstance(state, dict) and state.get("unit") == "lb" else "kg",
    }
    if not isinstance(state, dict):
        return out
    exercise_ids: set[str] = set()

    if on(levels, "metrics"):
        out["metrics"] = {**summarize(state, levels, today=today), "stats": stats(state, levels, today)}

    if on(levels, "workouts"):
        everything = [w for w in dated(state) if not before or w["d"] < before]
        page = everything[: max(1, min(100, limit))]
        notes = on(levels, "notes")
        out["workouts"] = {
            "list": [clean_workout(w, notes=notes) for w in page],
            "next": page[-1]["d"] if len(everything) > len(page) else None,
        }
        for workout in page:
            for entry in records(workout.get("entries")):
                exercise_ids.add(str(entry.get("id")))
        for lift in (out.get("metrics") or {}).get("stats", {}).get("lifts", []):
            exercise_ids.add(str(lift["id"]))

    if on(levels, "plans"):
        routines = [clean_routine(r) for r in records(state.get("routines")) if r.get("id") is not None]
        for routine in routines:
            for entry in routine["ex"]:
                exercise_ids.add(str(entry.get("id")))
        horizon = add_days(today, 28)
        floor = add_days(today, -7)
        plan = state.get("dayPlan") if isinstance(state.get("dayPlan"), dict) else {}
        day_plan = {d: v for d, v in plan.items() if is_iso(d) and floor <= d <= horizon}
        out["plans"] = {
            "routines": routines,
            "week": state.get("week") if isinstance(state.get("week"), dict) else {},
            "dayPlan": day_plan,
            # openGym's client takes the week start as a number: 1 for Monday, 0 for Sunday.
            "weekStart": 1 if state.get("weekStart", "mon") == "mon" else 0,
        }
        for key in ("queue", "rotation", "schedule"):
            if state.get(key):
                out["plans"][key] = state[key]

    if on(levels, "bodyweight"):
        entries = [e for e in records(state.get("bodyweight")) if is_iso(e.get("d"))]
        entries.sort(key=lambda e: e["d"])
        rows = []
        for entry in entries[-400:]:
            row = {"d": entry["d"], "w": num(entry.get("w"))}
            by = _by_of(entry.get("_by"))
            if by:
                row["_by"] = by
            rows.append(row)
        body: dict[str, Any] = {"entries": rows}
        if num(state.get("targetW")):
            body["targetW"] = num(state["targetW"])
        if isinstance(state.get("rateGoal"), dict):
            body["rateGoal"] = state["rateGoal"]
        out["bodyweight"] = body

    if on(levels, "measurements"):
        entries = [e for e in records(state.get("measurements")) if is_iso(e.get("d"))]
        entries.sort(key=lambda e: e["d"])
        rows = []
        for entry in entries[-200:]:
            row = {k: v for k, v in entry.items() if k not in ("t", "_ts", "_f", "_u", "note")}
            if on(levels, "notes") and isinstance(entry.get("note"), str) and entry["note"]:
                row["note"] = text(entry["note"], 500)
            rows.append(row)
        out["measurements"] = {
            "entries": rows,
            "custom": [
                {"id": c.get("id"), "name": text(c.get("name"), 60), **({"unit": c["unit"]} if c.get("unit") else {})}
                for c in records(state.get("customMeasurements"))
            ],
        }

    if on(levels, "notes"):
        floor = add_days(today, -90)
        source = state.get("dayNotes") if isinstance(state.get("dayNotes"), dict) else {}
        days: dict[str, Any] = {}
        for day, value in source.items():
            if not is_iso(day) or day < floor or not isinstance(value, dict):
                continue
            row: dict[str, Any] = {}
            if value.get("tag"):
                row["tag"] = text(value["tag"], 20)
            if value.get("text"):
                row["text"] = text(value["text"], 500)
            days[day] = row
        out["notes"] = {"days": days}

    if on(levels, "photos"):
        photos = progress_photos(state)
        out["photos"] = {
            "count": len(photos),
            "last": photos[-1]["d"] if photos else None,
            "items": list(reversed(photos[-60:])),
        }

    if on(levels, "nutrition"):
        out["nutrition"] = nutrition or {"status": "not-linked"}

    out["customEx"] = custom_names(state, sorted(exercise_ids))
    return out
