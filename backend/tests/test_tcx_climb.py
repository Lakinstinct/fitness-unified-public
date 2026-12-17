"""TCX climb, from a real Garmin export, and the gzipped file the registry now accepts."""

from __future__ import annotations

import gzip
from pathlib import Path

from app.modules.activities.parsers import registry, tcx
from app.modules.activities.parsers.base import ParseError

SAMPLE = Path(__file__).parent / "fixtures" / "garmin-sample.tcx"


def sample() -> bytes:
    return SAMPLE.read_bytes()


def test_a_real_tcx_export_now_has_a_climb():
    """Garmin's own sample file: before this, a TCX import showed no climb at all."""

    activity = tcx.parse(sample())
    assert activity.elevation_gain_m is not None
    assert activity.elevation_loss_m is not None
    assert activity.elevation_gain_m > 50
    assert activity.elevation_loss_m > 50


def test_the_climb_and_the_descent_agree_on_a_loop():
    """A loop ends where it started, so what went up has to come back down.

    The file's heights run 12.4 m to 43.2 m; a rule that counts noise on one side and not the
    other shows up here as a gap of tens of metres.
    """

    activity = tcx.parse(sample())
    gain = float(activity.elevation_gain_m)
    loss = float(activity.elevation_loss_m)
    assert abs(gain - loss) < 10, (gain, loss)


def test_a_flat_tcx_has_no_climb():
    flat = b"""<?xml version="1.0"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities><Activity Sport="Running"><Lap StartTime="2026-12-14T06:30:00Z">
    <TotalTimeSeconds>600</TotalTimeSeconds><DistanceMeters>2000</DistanceMeters>
    <Track>
      <Trackpoint><Time>2026-12-14T06:30:00Z</Time><DistanceMeters>0</DistanceMeters><AltitudeMeters>100</AltitudeMeters></Trackpoint>
      <Trackpoint><Time>2026-12-14T06:35:00Z</Time><DistanceMeters>1000</DistanceMeters><AltitudeMeters>100.2</AltitudeMeters></Trackpoint>
      <Trackpoint><Time>2026-12-14T06:40:00Z</Time><DistanceMeters>2000</DistanceMeters><AltitudeMeters>100.1</AltitudeMeters></Trackpoint>
    </Track>
  </Lap></Activity></Activities>
</TrainingCenterDatabase>
"""
    activity = tcx.parse(flat)
    # A fifth of a metre of wobble is not a climb.
    assert not activity.elevation_gain_m
    assert not activity.elevation_loss_m


def test_a_gzipped_file_is_unpacked_before_it_is_read():
    packed = gzip.compress(sample())
    plain = registry.decompress(packed, "run.tcx.gz")
    assert plain == sample()
    assert registry.detect("run.tcx.gz", None, packed) == "tcx"
    assert tcx.parse(plain).distance_m == tcx.parse(sample()).distance_m


def test_a_fit_gz_name_is_recognised():
    assert registry.detect("2026-12-14-run.fit.gz", None, b"\x1f\x8b\x08") == "fit"


def test_a_broken_gzip_says_so_rather_than_crashing():
    with pytest_raises():
        registry.decompress(b"\x1f\x8bnot really gzip", "run.fit.gz")


class pytest_raises:
    """A tiny stand-in so the test reads the same without importing pytest's fixture."""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        assert exc_type is ParseError, exc
        return True
