"""FIT parsing.

The field mapping mirrors Endurain's parser, which is the one this backend
replaces: ``session`` carries the summary, ``lap`` the intervals, ``record`` the
streams, and a strength file's ``set`` messages carry ``duration``,
``repetitions``, ``weight``, ``set_type``, ``start_time`` and the raw
``category``/``category_subtype``. ``exercise_title`` messages carry the names,
keyed by ``(exercise_category, exercise_name)``, which is how a set finds its
title.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import fitdecode

from app.modules.activities.parsers.base import (
    ParseError,
    ParsedActivity,
    ParsedLap,
    ParsedSet,
    ParsedStep,
    ParsedTitle,
)

# FIT timestamps count seconds from 1989-12-31T00:00:00Z.
_FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
_SEMICIRCLE = 180.0 / (2**31)

# FIT sport enum -> the merged app's activity type.
_SPORT = {
    "running": "running",
    "cycling": "cycling",
    "swimming": "swimming",
    "walking": "walking",
    "hiking": "hiking",
    "training": "strength_training",
    "fitness_equipment": "strength_training",
}


def _value(frame: fitdecode.FitDataMessage, name: str):
    try:
        return frame.get_value(name, fallback=None)
    except (KeyError, ValueError):
        return None


def _raw(frame: fitdecode.FitDataMessage, name: str):
    """The undecoded value: FIT enums arrive as numbers, not names.

    The set's ``category``/``category_subtype`` are stored raw because that is
    what the FIT profile means by them and what a set is keyed on; decoding
    them to strings would make the pair unmatchable against a title.
    """

    try:
        return frame.get_raw_value(name, fallback=None)
    except (KeyError, ValueError):
        return None


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _aware(value) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _semicircles(value) -> float | None:
    if value is None:
        return None
    return float(value) * _SEMICIRCLE


def parse(data: bytes) -> ParsedActivity:
    """Parse a FIT file into the importer's shape."""

    import io

    activity = ParsedActivity(source="fit")
    times: list[int] = []
    latlng: list[list[float]] = []
    altitude: list[float] = []
    heart_rate: list[int] = []
    speed: list[float] = []
    power: list[int] = []
    cadence: list[int] = []
    distance: list[float] = []

    set_index = 0
    lap_index = 0

    try:
        with fitdecode.FitReader(io.BytesIO(data)) as fit:
            for frame in fit:
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                name = frame.name

                if name == "file_id":
                    manufacturer = _value(frame, "manufacturer")
                    product = _value(frame, "product")
                    activity.tracker_manufacturer = (
                        str(manufacturer) if manufacturer is not None else None
                    )
                    activity.tracker_model = str(product) if product is not None else None

                elif name == "session":
                    sport = _value(frame, "sport")
                    sub_sport = _value(frame, "sub_sport")
                    mapped = _SPORT.get(str(sport)) or _SPORT.get(str(sub_sport))
                    activity.activity_type = mapped or "other"
                    if sub_sport == "strength_training":
                        activity.activity_type = "strength_training"
                    activity.start_time = activity.start_time or _aware(_value(frame, "start_time"))
                    activity.total_elapsed_time_s = _decimal(_value(frame, "total_elapsed_time"))
                    activity.total_timer_time_s = _decimal(_value(frame, "total_timer_time"))
                    activity.distance_m = _decimal(_value(frame, "total_distance"))
                    activity.average_hr = _value(frame, "avg_heart_rate")
                    activity.max_hr = _value(frame, "max_heart_rate")
                    activity.average_power = _value(frame, "avg_power")
                    activity.max_power = _value(frame, "max_power")
                    activity.average_cadence = _value(frame, "avg_cadence")
                    activity.max_cadence = _value(frame, "max_cadence")
                    activity.calories = _value(frame, "total_calories")
                    activity.elevation_gain_m = _decimal(_value(frame, "total_ascent"))
                    activity.elevation_loss_m = _decimal(_value(frame, "total_descent"))
                    activity.average_speed_mps = _decimal(_value(frame, "enhanced_avg_speed")) or _decimal(
                        _value(frame, "avg_speed")
                    )
                    activity.max_speed_mps = _decimal(_value(frame, "enhanced_max_speed")) or _decimal(
                        _value(frame, "max_speed")
                    )
                    start = _aware(_value(frame, "start_time"))
                    elapsed = _decimal(_value(frame, "total_elapsed_time"))
                    if start is not None and elapsed is not None:
                        activity.end_time = start + timedelta(seconds=float(elapsed))

                elif name == "lap":
                    lap = ParsedLap(index=lap_index)
                    lap_index += 1
                    lap.start_time = _aware(_value(frame, "start_time"))
                    lap.elapsed_time_s = _decimal(_value(frame, "total_elapsed_time"))
                    lap.timer_time_s = _decimal(_value(frame, "total_timer_time"))
                    lap.distance_m = _decimal(_value(frame, "total_distance"))
                    lap.average_speed_mps = _decimal(_value(frame, "enhanced_avg_speed")) or _decimal(
                        _value(frame, "avg_speed")
                    )
                    lap.average_hr = _value(frame, "avg_heart_rate")
                    lap.max_hr = _value(frame, "max_heart_rate")
                    lap.average_power = _value(frame, "avg_power")
                    lap.average_cadence = _value(frame, "avg_cadence")
                    activity.laps.append(lap)

                elif name == "record":
                    stamp = _aware(_value(frame, "timestamp"))
                    if stamp is None:
                        continue
                    times.append(int(stamp.timestamp()))
                    lat = _semicircles(_value(frame, "position_lat"))
                    lon = _semicircles(_value(frame, "position_long"))
                    if lat is not None and lon is not None:
                        latlng.append([round(lat, 7), round(lon, 7)])
                    else:
                        latlng.append([0.0, 0.0])
                    altitude.append(float(_value(frame, "enhanced_altitude") or _value(frame, "altitude") or 0.0))
                    hr = _value(frame, "heart_rate")
                    heart_rate.append(int(hr) if hr is not None else 0)
                    spd = _value(frame, "enhanced_speed") or _value(frame, "speed")
                    speed.append(float(spd) if spd is not None else 0.0)
                    pw = _value(frame, "power")
                    power.append(int(pw) if pw is not None else 0)
                    cad = _value(frame, "cadence")
                    cadence.append(int(cad) if cad is not None else 0)
                    dist = _value(frame, "distance")
                    distance.append(float(dist) if dist is not None else 0.0)

                elif name == "set":
                    item = ParsedSet(index=set_index)
                    set_index += 1
                    item.duration_s = _decimal(_value(frame, "duration"))
                    item.repetitions = _value(frame, "repetitions")
                    item.weight_kg = _decimal(_value(frame, "weight"))
                    set_type = _value(frame, "set_type")
                    item.set_type = str(set_type) if set_type is not None else None
                    item.start_time = _aware(_value(frame, "start_time")) or _aware(
                        _value(frame, "timestamp")
                    )
                    item.category = _raw(frame, "category")
                    item.category_subtype = _raw(frame, "category_subtype")
                    if item.category is None and item.category_subtype is not None:
                        item.category = 0
                    activity.sets.append(item)

                elif name == "exercise_title":
                    title = ParsedTitle(
                        exercise_category=_raw(frame, "exercise_category"),
                        exercise_name=_raw(frame, "exercise_name"),
                        wkt_step_name=str(_value(frame, "wkt_step_name") or ""),
                    )
                    if title.wkt_step_name.strip():
                        activity.titles.append(title)

                elif name == "workout_step":
                    activity.steps.append(
                        ParsedStep(
                            message_index=_value(frame, "message_index"),
                            duration_type=str(_value(frame, "duration_type"))
                            if _value(frame, "duration_type") is not None
                            else None,
                            duration_value=_decimal(_value(frame, "duration_value")),
                            target_type=str(_value(frame, "target_type"))
                            if _value(frame, "target_type") is not None
                            else None,
                            target_value=_decimal(_value(frame, "target_value")),
                            intensity=str(_value(frame, "intensity"))
                            if _value(frame, "intensity") is not None
                            else None,
                            notes=_value(frame, "notes"),
                            exercise_weight=_decimal(_value(frame, "exercise_weight")),
                            exercise_category=_value(frame, "exercise_category"),
                            exercise_name=_value(frame, "exercise_name"),
                        )
                    )
    except Exception as exc:  # fitdecode raises its own error types
        raise ParseError(f"not a readable FIT file: {exc}") from exc

    # A file carrying sets is a strength activity even when its session message
    # says nothing about the sport, which is common for app-written files.
    if activity.sets and activity.activity_type == "other":
        activity.activity_type = "strength_training"

    if activity.start_time is None and times:
        activity.start_time = datetime.fromtimestamp(times[0], timezone.utc)
    if activity.end_time is None and times:
        activity.end_time = datetime.fromtimestamp(times[-1], timezone.utc)
    if activity.total_elapsed_time_s is None and activity.start_time and activity.end_time:
        activity.total_elapsed_time_s = _decimal(
            (activity.end_time - activity.start_time).total_seconds()
        )

    if times:
        activity.streams["time"] = times
        activity.streams["heart_rate"] = heart_rate
        activity.streams["speed"] = [round(v, 3) for v in speed]
        activity.streams["power"] = power
        activity.streams["cadence"] = cadence
        activity.streams["altitude"] = [round(v, 2) for v in altitude]
        activity.streams["distance"] = [round(v, 2) for v in distance]
        if any(lat or lon for lat, lon in latlng):
            activity.streams["latlng"] = latlng

    return activity
