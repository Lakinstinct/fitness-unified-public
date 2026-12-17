"""Per-kilometre splits, computed once on the server.

The same rule the web app used to run in `web/src/lib/activity-geo.js`: walk the stored distance
stream, and every time it passes a whole kilometre, that is one split. The last partial piece is
kept only when it is worth reading (more than a tenth of a kilometre), which is what a runner
expects from a 7.3 km run: seven splits and a 300 m tail, not eight.

Everything here works from the stored samples only. Nothing is interpolated: a split's time is
the time at the sample where the kilometre was crossed, so the numbers match what the route
screen shows and what the file holds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

METRES_PER_KM = 1000.0
METRES_PER_MILE = 1609.344
# Below this, the tail is noise (a GPS wobble past the line), not a split worth a row.
TAIL_FRACTION = 0.1


@dataclass
class Split:
    """One row of the table."""

    index: int
    label: str
    metres: float
    seconds: float
    pace_s_per_km: float
    elevation_gain_m: float | None = None
    elevation_loss_m: float | None = None
    average_hr: int | None = None
    # Cadence-derived strides would go here. No parser we have records running cadence, so this
    # stays None and the view drops the column rather than printing an empty one.
    strides: int | None = None
    start_index: int = 0
    end_index: int = 0
    extra: dict = field(default_factory=dict)


def _cumulative(distance: list[float] | None) -> list[float]:
    """The distance at each sample, from the stored stream."""

    if not distance:
        return []
    return [float(value or 0.0) for value in distance]


def _as_list(values) -> list:
    return list(values) if isinstance(values, list) else []


def _gain_loss(altitude: list, start: int, end: int, threshold: float = 1.0) -> tuple[float | None, float | None]:
    """Climb and descent between two sample indexes, ignoring wobble under a metre."""

    if not altitude or end <= start:
        return None, None
    up = 0.0
    down = 0.0
    try:
        last = float(altitude[start])
    except (TypeError, ValueError):
        return None, None
    seen = False
    for raw in altitude[start + 1 : end + 1]:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        seen = True
        delta = value - last
        if delta >= threshold:
            up += delta
            last = value
        elif delta <= -threshold:
            down += -delta
            last = value
    if not seen:
        return None, None
    return round(up, 1), round(down, 1)


def _average_hr(heart_rate: list, start: int, end: int) -> int | None:
    """The mean heart rate across the split's samples, ignoring zeroes and gaps."""

    if not heart_rate:
        return None
    values = []
    for raw in heart_rate[start : end + 1]:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value > 0:
            values.append(value)
    if not values:
        return None
    return int(round(sum(values) / len(values)))


def splits(
    *,
    distance: list | None,
    time: list | None,
    altitude: list | None = None,
    heart_rate: list | None = None,
    unit: str = "km",
) -> list[Split]:
    """Split the activity at every whole unit, in order.

    `time` is epoch seconds per sample and `distance` metres per sample, both as stored. A
    missing or one-sample stream gives no splits rather than a wrong one.
    """

    cum = _cumulative(_as_list(distance))
    stamps = _as_list(time)
    if len(cum) < 2 or len(stamps) < 2:
        return []

    step = METRES_PER_MILE if unit == "mi" else METRES_PER_KM
    per_unit_seconds = step / METRES_PER_KM
    altitudes = _as_list(altitude)
    heart_rates = _as_list(heart_rate)

    out: list[Split] = []
    start = 0
    next_mark = step
    number = 1
    for i in range(1, len(cum)):
        while next_mark <= cum[i]:
            seconds = float(stamps[i]) - float(stamps[start])
            if seconds > 0:
                gain, loss = _gain_loss(altitudes, start, i)
                out.append(
                    Split(
                        index=number,
                        label=str(number),
                        metres=step,
                        seconds=round(seconds, 1),
                        pace_s_per_km=round(seconds / per_unit_seconds, 1),
                        elevation_gain_m=gain,
                        elevation_loss_m=loss,
                        average_hr=_average_hr(heart_rates, start, i),
                        start_index=start,
                        end_index=i,
                    )
                )
                number += 1
            start = i
            next_mark += step

    covered = cum[-1]
    done = len(out) * step
    rest = covered - done
    if rest > step * TAIL_FRACTION and len(stamps) > start:
        seconds = float(stamps[-1]) - float(stamps[start])
        if seconds > 0:
            gain, loss = _gain_loss(altitudes, start, len(cum) - 1)
            out.append(
                Split(
                    index=number,
                    label="+",
                    metres=round(rest, 1),
                    seconds=round(seconds, 1),
                    pace_s_per_km=round(seconds / (rest / METRES_PER_KM), 1),
                    elevation_gain_m=gain,
                    elevation_loss_m=loss,
                    average_hr=_average_hr(heart_rates, start, len(cum) - 1),
                    start_index=start,
                    end_index=len(cum) - 1,
                )
            )
    return out


def summary(rows: list[Split]) -> dict:
    """The few facts the table's header states, so the view does not recompute them."""

    if not rows:
        return {"count": 0, "fastest_index": None, "slowest_index": None}
    fastest = min(rows, key=lambda row: row.pace_s_per_km)
    slowest = max(rows, key=lambda row: row.pace_s_per_km)
    return {
        "count": len(rows),
        "fastest_index": fastest.index,
        "slowest_index": slowest.index if slowest.index != fastest.index else None,
    }


def to_payload(rows: list[Split], unit: str = "km") -> dict:
    """The JSON the route returns."""

    def number(value):
        return None if value is None else float(Decimal(str(value)))

    return {
        "unit": unit,
        "strides_available": any(row.strides is not None for row in rows),
        **summary(rows),
        "splits": [
            {
                "index": row.index,
                "label": row.label,
                "metres": number(row.metres),
                "seconds": number(row.seconds),
                "pace_s_per_km": number(row.pace_s_per_km),
                "elevation_gain_m": row.elevation_gain_m,
                "elevation_loss_m": row.elevation_loss_m,
                "average_hr": row.average_hr,
                "strides": row.strides,
            }
            for row in rows
        ],
    }
