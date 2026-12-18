"""The GPX parser: what a file says about itself, kept.

Two things a recording carries that the activity row needs, and that the parser
used to drop: its name, and the sport it says it was. Without them every imported
file was called after its filename and filed as "other".
"""

from __future__ import annotations

from app.modules.activities.parsers import gpx


def a_gpx(kind: str | None = "running", name: str | None = "Morning run") -> bytes:
    """A minimal GPX with two fixes, and whatever name and type it is given."""

    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">\n'
        " <trk>"
    )
    if name is not None:
        head += f"<name>{name}</name>"
    if kind is not None:
        head += f"<type>{kind}</type>"
    head += (
        "<trkseg>\n"
        '  <trkpt lat="12.9716" lon="77.5946"><ele>920</ele>'
        "<time>2026-12-01T10:00:00Z</time></trkpt>\n"
        '  <trkpt lat="12.9726" lon="77.5956"><ele>921</ele>'
        "<time>2026-12-01T10:01:00Z</time></trkpt>\n"
        "</trkseg></trk></gpx>"
    )
    return head.encode()


def test_the_track_name_is_kept():
    assert gpx.parse(a_gpx()).name == "Morning run"


def test_a_file_without_a_name_leaves_it_to_the_importer():
    """None, not an empty string, so the importer's filename fallback still runs."""

    assert gpx.parse(a_gpx(name=None)).name is None


def test_a_long_name_is_cut_to_the_column():
    """The name column holds 250 characters; a title must not fail the import."""

    assert len(gpx.parse(a_gpx(name="x" * 400)).name) == 250


def test_the_sport_the_file_names_is_kept():
    assert gpx.parse(a_gpx("running")).activity_type == "running"


def test_the_common_ways_a_file_spells_a_sport():
    assert gpx.parse(a_gpx("Ride")).activity_type == "cycling"
    assert gpx.parse(a_gpx("Mountain Biking")).activity_type == "cycling"
    assert gpx.parse(a_gpx("hiking")).activity_type == "walking"
    assert gpx.parse(a_gpx("swimming")).activity_type == "swimming"


def test_a_sport_the_app_does_not_have_stays_other():
    """A wrong label is worse than a missing one, so anything unknown stays other."""

    assert gpx.parse(a_gpx("kitesurfing")).activity_type == "other"
    assert gpx.parse(a_gpx(None)).activity_type == "other"
