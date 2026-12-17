"""The place an activity started from, looked up once and kept.

Endurain's activity header reads "BENGALURU, INDIA - 14 Dec 2026, 12:00 PM"; the
place comes from a reverse lookup of the first position in the file. Nominatim is
the free source for it, and its usage policy is the whole constraint: one request
a second, an identifying User-Agent, and no bulk querying. So this module

  * asks at most once a second, process-wide, whatever the import queue is doing;
  * caches the answer per rounded coordinate, so the same start point (a park, a
    gym, the same street corner every morning) is never looked up twice;
  * never raises into an import. A slow, throttled or broken geocoder leaves the
    place empty, which the screen prints as no place rather than a wrong one.

Nothing here touches the network in tests: every entry point takes an optional
transport, so a test hands it an httpx.MockTransport.
"""

from __future__ import annotations

import logging
import threading
import time
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.core.config import get_settings
from app.modules.activities.models import Activity, GeocodePlace
from app.modules.activities.parsers.base import ParsedActivity

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
# Three decimals is about 110 m. The same park, gym or junction falls in one cell,
# the next street over does not, and a whole city does not collapse into one entry.
CELL_DECIMALS = 3
# City level. The header wants "Bengaluru, India", not the road outside the door,
# which is what a zoom of 18 would return.
ZOOM = 10


class GeocodeUnavailable(RuntimeError):
    """The geocoder could not answer. Never fatal: the place is left empty."""


_lock = threading.Lock()
_last_call = 0.0


def cell_of(lat: float, lon: float) -> tuple[Decimal, Decimal]:
    """The rounded coordinate a cache row is keyed by."""

    return (
        Decimal(f"{float(lat):.{CELL_DECIMALS}f}"),
        Decimal(f"{float(lon):.{CELL_DECIMALS}f}"),
    )


def label_from(payload: dict) -> str | None:
    """The place name for a header, from a Nominatim reverse answer, or None.

    Nominatim names a settlement under whichever key fits what it is: a city, a
    town, a village, a municipality. Any of them reads the same in a header, so
    the first present wins. A place with no settlement name at all (a mountain, a
    stretch of water) falls back to the first part of its display name, which is
    what a person would call it.
    """

    address = payload.get("address") or {}
    country = str(address.get("country") or "").strip()
    for key in (
        "city",
        "town",
        "village",
        "municipality",
        "hamlet",
        "county",
        "state_district",
        "state",
    ):
        name = str(address.get(key) or "").strip()
        if name:
            return f"{name}, {country}" if country else name
    display = str(payload.get("display_name") or "").strip()
    first = display.split(",")[0].strip() if display else ""
    if first:
        return f"{first}, {country}" if country else first
    return None


def _wait_for_slot() -> None:
    """Hold the process to one request a second, as the policy asks.

    The lock is held across the sleep on purpose: two imports finishing together
    must queue, not both decide the coast is clear.
    """

    global _last_call
    gap = get_settings().geocode_min_interval_s
    with _lock:
        wait = _last_call + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()


def reverse(
    lat: float, lon: float, *, transport: httpx.BaseTransport | None = None
) -> str | None:
    """One reverse lookup. Raises GeocodeUnavailable when it cannot answer."""

    settings = get_settings()
    params = {
        "format": "jsonv2",
        "lat": f"{float(lat):.6f}",
        "lon": f"{float(lon):.6f}",
        "zoom": ZOOM,
        "addressdetails": 1,
    }
    headers = {
        "User-Agent": settings.geocode_user_agent,
        "Accept": "application/json",
    }
    _wait_for_slot()
    try:
        with httpx.Client(transport=transport, timeout=settings.geocode_timeout_s) as client:
            answer = client.get(NOMINATIM_URL, params=params, headers=headers)
    except httpx.HTTPError as exc:  # a timeout, a refused connection, a DNS failure
        raise GeocodeUnavailable(str(exc)) from exc
    if answer.status_code != 200:
        raise GeocodeUnavailable(f"HTTP {answer.status_code}")
    try:
        payload = answer.json()
    except ValueError as exc:
        raise GeocodeUnavailable("the answer was not JSON") from exc
    if not isinstance(payload, dict):
        raise GeocodeUnavailable("the answer was not an object")
    return label_from(payload)


def cached(db: DbSession, lat: float, lon: float) -> tuple[bool, str | None]:
    """Whether this cell has been asked about, and what came back.

    A row with an empty place is an answer too: the geocoder had nothing for that
    cell, and the next activity from it should not ask again.
    """

    lat_cell, lon_cell = cell_of(lat, lon)
    row = db.scalar(
        select(GeocodePlace).where(GeocodePlace.lat == lat_cell, GeocodePlace.lon == lon_cell)
    )
    return (row is not None, row.place if row is not None else None)


def place_for(
    db: DbSession, lat: float, lon: float, *, transport: httpx.BaseTransport | None = None
) -> str | None:
    """The place for a coordinate: from the cache when it is there, else looked up."""

    known, place = cached(db, lat, lon)
    if known:
        return place
    if not get_settings().geocode_enabled:
        return None

    try:
        place = reverse(lat, lon, transport=transport)
    except GeocodeUnavailable as exc:
        # Not cached: a failure is not an answer, so the next import from this cell
        # tries again rather than inheriting the outage for good.
        logger.info("place for %s,%s left empty: %s", lat, lon, exc)
        return None

    lat_cell, lon_cell = cell_of(lat, lon)
    db.add(GeocodePlace(lat=lat_cell, lon=lon_cell, place=place))
    try:
        db.commit()
    except IntegrityError:
        # Two imports from the same cell raced; the other one's row is the answer.
        db.rollback()
        known, place = cached(db, lat, lon)
        return place
    return place


def first_position_of(pairs: list) -> tuple[float, float] | None:
    """The first usable position in a latlng series, or None.

    A watch that never got a fix writes 0,0, which sits in the Gulf of Guinea and
    would otherwise become every such activity's place.
    """

    for pair in pairs or []:
        try:
            lat, lon = float(pair[0]), float(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        if lat == 0 and lon == 0:
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            continue
        return lat, lon
    return None


def first_position(parsed: ParsedActivity) -> tuple[float, float] | None:
    """The first usable position in a parsed file, or None for a treadmill run."""

    return first_position_of((parsed.streams or {}).get("latlng") or [])


def attach_place(
    db: DbSession,
    activity: Activity,
    parsed: ParsedActivity,
    *,
    transport: httpx.BaseTransport | None = None,
) -> str | None:
    """Look up and store the place of an activity that has just been saved."""

    position = first_position(parsed)
    if position is None:
        return None
    place = place_for(db, position[0], position[1], transport=transport)
    if place:
        activity.place = place
        db.add(activity)
        db.commit()
    return place
