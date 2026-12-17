"""TCX parsing.

Read with the standard library's XML parser rather than a third-party reader,
so the import pipeline has one fewer dependency to pin. The elements read are
the ones a Garmin export writes: ``Lap`` totals and ``Trackpoint`` samples.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from xml.etree import ElementTree

from app.modules.activities.parsers.base import ParseError, ParsedActivity, ParsedLap

_SPORT = {
    "Running": "running",
    "Biking": "cycling",
    "Other": "other",
}


def _local(tag: str) -> str:
    """The tag without its namespace."""

    return tag.split("}")[-1]


def _find(node, path: str):
    """Find a child by local name, ignoring the document's namespace.

    ElementTree matches a plain tag only when the document is un-namespaced, and
    every real TCX file is namespaced, so the walk compares local names.
    """

    current = node
    for segment in path.split("/"):
        match = None
        for child in current:
            if _local(child.tag) == segment:
                match = child
                break
        if match is None:
            return None
        current = match
    return current


def _text(node, path: str) -> str | None:
    found = _find(node, path)
    if found is None or found.text is None:
        return None
    return found.text.strip()


def _decimal(node, path: str) -> Decimal | None:
    value = _text(node, path)
    if value is None:
        return None
    try:
        return Decimal(value)
    except Exception:
        return None


def _int(node, path: str) -> int | None:
    value = _decimal(node, path)
    return int(value) if value is not None else None


def _stamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse(data: bytes) -> ParsedActivity:
    """Parse a TCX file."""

    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise ParseError(f"not a readable TCX file: {exc}") from exc

    activity_node = None
    for node in root.iter():
        if _local(node.tag) == "Activity":
            activity_node = node
            break
    if activity_node is None:
        raise ParseError("the TCX file has no Activity element")

    activity = ParsedActivity(source="tcx")
    activity.activity_type = _SPORT.get(activity_node.get("Sport", ""), "other")

    times: list[int] = []
    latlng: list[list[float]] = []
    altitude: list[float] = []
    heart_rate: list[int] = []
    distance: list[float] = []
    speed: list[float] = []

    lap_index = 0
    for lap_node in activity_node:
        if _local(lap_node.tag) != "Lap":
            continue
        lap = ParsedLap(index=lap_index)
        lap_index += 1
        lap.start_time = _stamp(lap_node.get("StartTime"))
        lap.elapsed_time_s = _decimal(lap_node, "TotalTimeSeconds")
        lap.timer_time_s = lap.elapsed_time_s
        lap.distance_m = _decimal(lap_node, "DistanceMeters")
        lap.average_hr = _int(lap_node, "AverageHeartRateBpm/Value")
        lap.max_hr = _int(lap_node, "MaximumHeartRateBpm/Value")
        lap.average_cadence = _int(lap_node, "Cadence")
        if lap.distance_m is not None and lap.elapsed_time_s and lap.elapsed_time_s > 0:
            lap.average_speed_mps = Decimal(
                str(round(float(lap.distance_m) / float(lap.elapsed_time_s), 4))
            )
        activity.laps.append(lap)

        for point in lap_node.iter():
            if _local(point.tag) != "Trackpoint":
                continue
            stamp = _stamp(_text(point, "Time"))
            if stamp is None:
                continue
            times.append(int(stamp.timestamp()))
            lat = _decimal(point, "Position/LatitudeDegrees")
            lon = _decimal(point, "Position/LongitudeDegrees")
            latlng.append([float(lat or 0), float(lon or 0)])
            altitude.append(float(_decimal(point, "AltitudeMeters") or 0))
            heart_rate.append(_int(point, "HeartRateBpm/Value") or 0)
            distance.append(float(_decimal(point, "DistanceMeters") or 0))
            speed.append(0.0)

    if not times:
        raise ParseError("the TCX file has no track points")

    for index in range(1, len(times)):
        seconds = times[index] - times[index - 1]
        step = distance[index] - distance[index - 1]
        speed[index] = round(step / seconds, 3) if seconds > 0 else 0.0

    activity.start_time = datetime.fromtimestamp(times[0], timezone.utc)
    activity.end_time = datetime.fromtimestamp(times[-1], timezone.utc)
    activity.total_elapsed_time_s = Decimal(str(times[-1] - times[0]))
    activity.total_timer_time_s = activity.total_elapsed_time_s
    if activity.laps:
        activity.distance_m = sum(
            (lap.distance_m or Decimal(0) for lap in activity.laps), Decimal(0)
        )
    if activity.total_elapsed_time_s and activity.total_elapsed_time_s > 0 and activity.distance_m:
        activity.average_speed_mps = Decimal(
            str(round(float(activity.distance_m) / float(activity.total_elapsed_time_s), 4))
        )
    # The climb and the descent, from the same altitude samples the profile is drawn from. TCX
    # carries one altitude per trackpoint and Garmin's schema has no summary of it, so it has to
    # be worked out here; before this a TCX import showed no climb at all. The rule is the one the
    # GPX reader uses today, a step counts once it clears half a metre, so the two formats agree
    # on the same hills until the rule changes in both places together.
    gain = 0.0
    loss = 0.0
    if len(altitude) > 1:
        previous = altitude[0]
        for value in altitude[1:]:
            delta = value - previous
            if delta > 0.5:
                gain += delta
                previous = value
            elif delta < -0.5:
                loss += -delta
                previous = value
    if gain or loss:
        activity.elevation_gain_m = Decimal(str(round(gain, 2)))
        activity.elevation_loss_m = Decimal(str(round(loss, 2)))

    measured = [value for value in heart_rate if value]
    if measured:
        activity.average_hr = int(sum(measured) / len(measured))
        activity.max_hr = max(measured)
    if speed:
        activity.max_speed_mps = Decimal(str(max(speed)))

    activity.streams["time"] = times
    activity.streams["latlng"] = latlng
    activity.streams["altitude"] = [round(value, 2) for value in altitude]
    activity.streams["distance"] = [round(value, 2) for value in distance]
    activity.streams["speed"] = speed
    if measured:
        activity.streams["heart_rate"] = heart_rate
    return activity
