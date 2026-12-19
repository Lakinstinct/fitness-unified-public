"""GPX parsing, the format the phone sends."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from decimal import Decimal

import gpxpy

from app.modules.activities import climb
from app.modules.activities.parsers.base import ParseError, ParsedActivity, ParsedLap

_EARTH_RADIUS_M = 6371008.8

def _haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(h))


def _hr_from_extensions(point) -> int:
    """Read a heart rate out of a track point's extension XML, when present."""

    for extension in getattr(point, "extensions", []) or []:
        for node in extension.iter():
            tag = node.tag.split("}")[-1].lower()
            if tag in ("hr", "heartratebpm") and (node.text or "").strip().isdigit():
                return int(node.text.strip())
    return 0


# The app stores six activity types. A GPX ``<type>`` is free text, so this is a
# table rather than a parser: anything not named here stays "other", because a
# wrong label is worse than a missing one.
_ACTIVITY_TYPES = {
    "running": "running",
    "run": "running",
    "trail_running": "running",
    "treadmill_running": "running",
    "track_running": "running",
    "cycling": "cycling",
    "ride": "cycling",
    "bike": "cycling",
    "biking": "cycling",
    "road_cycling": "cycling",
    "mountain_biking": "cycling",
    "gravel_cycling": "cycling",
    "e_bike": "cycling",
    "ebike": "cycling",
    "swimming": "swimming",
    "swim": "swimming",
    "open_water_swimming": "swimming",
    "walking": "walking",
    "walk": "walking",
    "hiking": "walking",
    "hike": "walking",
    "trail_walking": "walking",
    "strength_training": "strength_training",
    "weight_training": "strength_training",
    # Some exporters write the number Garmin uses instead of a word.
    "1": "running",
    "2": "cycling",
    "3": "walking",
    "5": "swimming",
}


def _activity_type(gpx) -> str:
    """The sport the file names, in the app's own six values."""

    for track in gpx.tracks:
        raw = (track.type or "").strip().lower().replace("-", "_").replace(" ", "_")
        if raw:
            return _ACTIVITY_TYPES.get(raw, "other")
    return "other"


def _track_name(gpx) -> str | None:
    """The name the recording carried.

    gpxpy exposes <metadata><name> as the file's own name and keeps the track's name on the
    track. The file's name wins, because that is the title the recorder wrote; some exporters
    fill only one of the two, so both are read. The activity column holds 250 characters, so a
    longer name is cut rather than refused: a file that parses must not fail on its title.
    """

    declared = (getattr(gpx, "name", None) or "").strip()
    if declared:
        return declared[:250]
    for track in gpx.tracks:
        name = (track.name or "").strip()
        if name:
            return name[:250]
    return None


def parse(data: bytes) -> ParsedActivity:
    """Parse a GPX file."""

    try:
        gpx = gpxpy.parse(data)
    except Exception as exc:
        raise ParseError(f"not a readable GPX file: {exc}") from exc

    points = [point for track in gpx.tracks for segment in track.segments for point in segment.points]
    if not points:
        points = [point for route in gpx.routes for point in route.points]
    if not points:
        raise ParseError("the GPX file has no track points")

    activity = ParsedActivity(
        source="gpx", activity_type=_activity_type(gpx), name=_track_name(gpx)
    )
    times: list[int] = []
    latlng: list[list[float]] = []
    altitude: list[float] = []
    heart_rate: list[int] = []
    distance: list[float] = []
    speed: list[float] = []

    total = 0.0
    previous: tuple[float, float] | None = None
    previous_alt: float | None = None
    previous_time: datetime | None = None

    for point in points:
        stamp = point.time
        if stamp is not None and stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp is None:
            continue
        current = (point.latitude, point.longitude)
        if previous is not None:
            step = _haversine(previous, current)
            # Ignore GPS jitter below a metre.
            if step > 1.0:
                total += step
        previous = current

        alt = point.elevation or 0.0

        if previous_time is not None:
            seconds = max((stamp - previous_time).total_seconds(), 0.0)
            speed.append(round(_haversine(previous, current) / seconds, 3) if seconds else 0.0)
        else:
            speed.append(0.0)
        previous_time = stamp

        times.append(int(stamp.timestamp()))
        latlng.append([round(point.latitude, 7), round(point.longitude, 7)])
        altitude.append(round(alt, 2))
        heart_rate.append(_hr_from_extensions(point))
        distance.append(round(total, 2))

    activity.start_time = datetime.fromtimestamp(times[0], timezone.utc)
    activity.end_time = datetime.fromtimestamp(times[-1], timezone.utc)
    activity.total_elapsed_time_s = Decimal(str(times[-1] - times[0]))
    activity.total_timer_time_s = activity.total_elapsed_time_s
    activity.distance_m = Decimal(str(round(total, 2)))
    # The climb comes from the shared rule, so GPX and TCX answer the same question the same way.
    gain, loss = climb.compute(altitude, climb.from_settings(), times)
    activity.elevation_gain_m = Decimal(str(round(gain, 2)))
    activity.elevation_loss_m = Decimal(str(round(loss, 2)))
    if activity.total_elapsed_time_s and activity.total_elapsed_time_s > 0:
        activity.average_speed_mps = Decimal(
            str(round(float(activity.distance_m) / float(activity.total_elapsed_time_s), 4))
        )
    if speed:
        activity.max_speed_mps = Decimal(str(max(speed)))
    measured = [value for value in heart_rate if value]
    if measured:
        activity.average_hr = int(sum(measured) / len(measured))
        activity.max_hr = max(measured)

    activity.streams["time"] = times
    activity.streams["latlng"] = latlng
    activity.streams["altitude"] = altitude
    activity.streams["distance"] = distance
    activity.streams["speed"] = speed
    if measured:
        activity.streams["heart_rate"] = heart_rate

    activity.laps.append(
        ParsedLap(
            index=0,
            start_time=activity.start_time,
            elapsed_time_s=activity.total_elapsed_time_s,
            timer_time_s=activity.total_timer_time_s,
            distance_m=activity.distance_m,
            average_speed_mps=activity.average_speed_mps,
            average_hr=activity.average_hr,
            max_hr=activity.max_hr,
        )
    )
    return activity

