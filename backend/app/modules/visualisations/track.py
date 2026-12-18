"""Route geometry for the activity graphics.

Pure functions, standard library only. The positions come out of the ``latlng``
stream the activity parsers already write (``[[lat, lon], ...]``), so nothing
here needs a database, a tile server or an imaging library.

The same geometry is mirrored in ``web/src/lib/route-graphic.js`` for the client
side, and ``shared/route-fixture.json`` holds the case both of them must agree
on: same input, same path string, to the tenth of a unit.
"""

from __future__ import annotations

import math
from html import escape
from collections.abc import Iterable, Sequence

EARTH_RADIUS_M = 6371008.8

# A recorded route is a series of fixes, and a pause in the middle of one is not
# a straight line across the map. A jump longer than this between consecutive
# samples starts a new stroke instead.
MAX_GAP_M = 1000.0

# The canvas is described in arbitrary units and scaled by CSS, so one number
# sets the resolution of the path data, not the size on screen.
WIDTH = 1000
PADDING = 8.0
MIN_HEIGHT = 120.0
MAX_HEIGHT = 1200.0


def number(value: object) -> float:
    """A stored value as a number, or NaN.

    Explicit rather than ``float()``, because ``float(None)`` raises while
    ``Number(null)`` in JavaScript is 0, and ``float(True)`` is 1: two languages
    reading the same JSON must not disagree about what a position is.
    """

    if isinstance(value, bool):
        return math.nan
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return math.nan
    return math.nan


def usable(pair: object) -> bool:
    """Whether a stored value is a position: two finite numbers, in range, not the null island."""

    try:
        lat = number(pair[0])  # type: ignore[index]
        lon = number(pair[1])  # type: ignore[index]
    except (IndexError, KeyError, TypeError):
        return False
    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and abs(lat) <= 90.0
        and abs(lon) <= 180.0
        and not (lat == 0.0 and lon == 0.0)
    )


def clean(points: Iterable) -> list[tuple[float, float]]:
    """The positions in a stream, as ``(lat, lon)``, with everything else dropped."""

    out: list[tuple[float, float]] = []
    for pair in points or ():
        if usable(pair):
            out.append((number(pair[0]), number(pair[1])))  # type: ignore[index]
    return out


def haversine_m(a: Sequence[float], b: Sequence[float]) -> float:
    """Ground distance in metres between two ``(lat, lon)`` pairs."""

    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2.0) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def gap_threshold(
    points: Sequence[tuple[float, float]], max_gap_m: float = MAX_GAP_M
) -> float:
    """How far apart two fixes may be before the recording is treated as paused.

    A gap is a hole, not simply a long step. The boundary is ten times the usual
    step between fixes, and never under ``max_gap_m``: a track sampled once a
    kilometre must not be shredded into unconnected dots, while one sampled every
    five seconds that vanishes for two minutes must be broken. Two fixes are one
    line, and there is no cadence to judge them by.
    """

    if len(points) < 3:
        return math.inf
    steps = sorted(haversine_m(points[i - 1], points[i]) for i in range(1, len(points)))
    return max(max_gap_m, 10.0 * steps[len(steps) // 2])


def split_gaps(
    points: Sequence[tuple[float, float]], max_gap_m: float = MAX_GAP_M
) -> list[list[tuple[float, float]]]:
    """Break a track where the recording paused, so no stroke crosses the gap."""

    threshold = gap_threshold(points, max_gap_m)
    segments: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    for point in points:
        if current and haversine_m(current[-1], point) > threshold:
            segments.append(current)
            current = [point]
        else:
            current.append(point)
    if current:
        segments.append(current)
    return [segment for segment in segments if len(segment) >= 2]


def project(point: Sequence[float]) -> tuple[float, float]:
    """Web mercator, in the unit square, y growing down so it maps onto SVG."""

    lat, lon = point
    x = (lon + 180.0) / 360.0
    y = 0.5 - math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0)) / (2.0 * math.pi)
    return (x, y)


def _tenth(value: float) -> float:
    """Round half up to one decimal, the same way in both languages."""

    return math.floor(value * 10.0 + 0.5) / 10.0


def _fmt(value: float) -> str:
    return f"{_tenth(value):.1f}"


class _Fit:
    """A projection of mercator points onto a canvas of a fixed width."""

    def __init__(
        self,
        points: Sequence[tuple[float, float]],
        *,
        width: float,
        padding: float,
        min_height: float,
        max_height: float,
    ) -> None:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        self.min_x, self.max_x = min(xs), max(xs)
        self.min_y, self.max_y = min(ys), max(ys)
        self.raw_span_x = self.max_x - self.min_x
        self.raw_span_y = self.max_y - self.min_y
        span_x = max(self.raw_span_x, 1e-12)
        span_y = max(self.raw_span_y, 1e-12)
        # The canvas takes the shape of the route, within limits: a 10:1
        # out-and-back should not become a hairline, a square loop should not
        # become a letterbox.
        height = min(max(width * span_y / span_x, min_height), max_height)
        inner_w = width - 2.0 * padding
        inner_h = height - 2.0 * padding
        scale = min(inner_w / span_x, inner_h / span_y)
        self.offset_x = padding + (inner_w - span_x * scale) / 2.0
        self.offset_y = padding + (inner_h - span_y * scale) / 2.0
        self.scale = scale
        self.width = width
        self.height = height

    def x(self, value: float) -> float:
        return self.offset_x + (value - self.min_x) * self.scale

    def y(self, value: float) -> float:
        return self.offset_y + (value - self.min_y) * self.scale

    @property
    def view_box(self) -> str:
        return f"0 0 {_fmt(self.width)} {_fmt(self.height)}"


def _strokes(
    segments: Sequence[Sequence[tuple[float, float]]], fit: _Fit
) -> list[str]:
    return [
        "M " + " L ".join(f"{_fmt(fit.x(x))} {_fmt(fit.y(y))}" for x, y in segment)
        for segment in segments
    ]


def route_geometry(
    points: Iterable,
    *,
    width: float = WIDTH,
    padding: float = PADDING,
    min_height: float = MIN_HEIGHT,
    max_height: float = MAX_HEIGHT,
    max_gap_m: float = MAX_GAP_M,
) -> dict | None:
    """Everything the SVG needs for one activity, or ``None`` if there is no route in it.

    ``None`` is the answer for a strength session, a treadmill run, or a file
    whose positions were all unusable: the caller draws nothing rather than an
    empty frame.
    """

    positions = clean(points)
    segments = split_gaps(positions, max_gap_m)
    if not segments:
        return None

    projected = [[project(point) for point in segment] for segment in segments]
    fit = _Fit(
        [point for segment in projected for point in segment],
        width=width,
        padding=padding,
        min_height=min_height,
        max_height=max_height,
    )
    if fit.raw_span_x < 1e-9 and fit.raw_span_y < 1e-9:
        # Every fix in the same place: a dot is not a route.
        return None
    distance = sum(haversine_m(positions[i - 1], positions[i]) for i in range(1, len(positions)))

    return {
        "view_box": fit.view_box,
        "width": _tenth(width),
        "height": _tenth(fit.height),
        "paths": _strokes(projected, fit),
        "point_count": len(positions),
        "segment_count": len(segments),
        "distance_m": _tenth(distance),
        "start": (_tenth(fit.x(projected[0][0][0])), _tenth(fit.y(projected[0][0][1]))),
        "end": (_tenth(fit.x(projected[-1][-1][0])), _tenth(fit.y(projected[-1][-1][1]))),
    }


def route_svg(
    geometry: dict,
    *,
    color: str = "#111111",
    stroke_width: float = 2.0,
    background: str | None = None,
    label: str = "Activity route",
) -> str:
    """One activity's route as a standalone SVG document."""

    body = "\n".join(
        f'  <path d="{d}" fill="none" stroke="{color}" stroke-width="{stroke_width:g}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        for d in geometry["paths"]
    )
    end_x, end_y = geometry["end"]
    radius = max(2.0, geometry["width"] * 0.012)
    back = (
        f'  <rect width="100%" height="100%" fill="{background}"/>\n' if background else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{geometry["view_box"]}" '
        f'width="{_fmt(geometry["width"])}" height="{_fmt(geometry["height"])}" '
        f'role="img" aria-label="{escape(label, quote=True)}" preserveAspectRatio="xMidYMid meet">\n'
        f"{back}{body}\n"
        f'  <circle cx="{_fmt(end_x)}" cy="{_fmt(end_y)}" r="{_fmt(radius)}" fill="{color}"/>\n'
        f"</svg>\n"
    )


def poster_svg(
    tracks: Iterable[Iterable],
    *,
    width: float = WIDTH,
    padding: float = PADDING,
    min_height: float = 320.0,
    max_height: float = 1400.0,
    alpha: float = 0.3,
    stroke_width: float = 0.6,
    color: str = "#111111",
    max_gap_m: float = MAX_GAP_M,
) -> str | None:
    """Every activity on one canvas: the Strava-art poster.

    ``alpha`` is calibrated for volume. At 0.3 shared roads build up to black
    while one-off detours stay faint, which is what makes the picture read. With
    a handful of activities the same value is grey noise, so raise it.
    """

    prepared: list[list[list[tuple[float, float]]]] = []
    for track in tracks:
        segments = split_gaps(clean(track), max_gap_m)
        if segments:
            prepared.append([[project(point) for point in segment] for segment in segments])
    if not prepared:
        return None

    fit = _Fit(
        [point for track in prepared for segment in track for point in segment],
        width=width,
        padding=padding,
        min_height=min_height,
        max_height=max_height,
    )
    body: list[str] = []
    for track in prepared:
        for stroke in _strokes(track, fit):
            body.append(
                f'  <path d="{stroke}" fill="none" stroke="{color}" '
                f'stroke-width="{stroke_width:g}" stroke-opacity="{alpha:g}" '
                f'stroke-linecap="round" stroke-linejoin="round"/>'
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{fit.view_box}" '
        f'width="{_fmt(fit.width)}" height="{_fmt(fit.height)}" '
        f'role="img" aria-label="Every activity, on one canvas" '
        f'preserveAspectRatio="xMidYMid meet">\n' + "\n".join(body) + "\n</svg>\n"
    )
