"""Write the GPX the climb tests read, so the fixture is reproducible rather than personal.

The climb tests used to read /tmp/run-morning.gpx, a 7.3 km loop that existed on one machine
and nowhere else: the suite failed on any other checkout. This writes the same kind of file —
a closed loop, five-second fixes, rolling terrain with two climbs — into
tests/fixtures/morning-run.gpx, and the tests read that.

    python tests/fixtures/make_gpx.py

Changing the shape here changes the figures the climb tests assert; regenerate and update them
together.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).with_name("morning-run.gpx")
LAT0, LON0 = 12.9716, 77.5946          # Cubbon Park, Bengaluru
POINTS = 1260                           # 7.2 km at 2 s fixes
STEP_S = 2
START = datetime(2026, 12, 14, 1, 0, 0)


def height(frac: float) -> float:
    """Two climbs and two descents, back to where it started, so the loop closes.

    Smooth on purpose: a recording whose elevation only ever changes by a few centimetres
    between two-second fixes is exactly the case the per-step rule under-reads, which is what
    the climb tests are about.
    """

    return 900.0 + 52.0 * math.sin(frac * 2 * math.pi * 2)


def main() -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="fitness-unified tests" '
        'xmlns="http://www.topografix.com/GPX/1/1">',
        "  <metadata><name>Morning loop</name></metadata>",
        "  <trk><name>Morning loop</name><type>running</type><trkseg>",
    ]
    for i in range(POINTS):
        frac = i / (POINTS - 1)
        angle = frac * 2 * math.pi * 1.05
        lat = LAT0 + 0.0105 * math.sin(angle) * 0.9
        lon = LON0 + 0.0105 * math.cos(angle)
        stamp = (START + timedelta(seconds=i * STEP_S)).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines.append(
            f'    <trkpt lat="{lat:.6f}" lon="{lon:.6f}"><ele>{height(frac):.1f}</ele>'
            f"<time>{stamp}</time></trkpt>"
        )
    lines += ["  </trkseg></trk>", "</gpx>", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {POINTS} points)")


if __name__ == "__main__":
    main()
