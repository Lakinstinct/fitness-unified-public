"""The route geometry, with no database and no browser in the way.

The fixture in ``shared/route-fixture.json`` is the contract between this module
and ``web/src/lib/route-graphic.js``: the same points must produce the same path
string in both languages, or the app and a share image would disagree about what
the user did.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.modules.visualisations.track import (
    clean,
    haversine_m,
    poster_svg,
    route_geometry,
    route_svg,
    split_gaps,
    usable,
)

FIXTURE = Path(__file__).resolve().parents[2] / "shared" / "route-fixture.json"

# Two clusters about 5 km apart, the way a paused recording comes back.
PAUSED = [
    [12.9716, 77.5946],
    [12.9726, 77.5956],
    [12.9736, 77.5966],
    [12.9936, 77.6166],
    [12.9946, 77.6176],
]


def case() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def geometry(points, **kwargs):
    return route_geometry(points, **kwargs)


def test_both_languages_draw_the_same_line():
    data = case()
    drawn = route_geometry(
        data["points"],
        width=data["width"],
        padding=data["padding"],
        min_height=data["min_height"],
        max_height=data["max_height"],
        max_gap_m=data["max_gap_m"],
    )
    assert drawn is not None
    assert drawn["paths"] == data["expected"]["paths"]
    assert drawn["view_box"] == data["expected"]["view_box"]
    assert [list(drawn["start"]), list(drawn["end"])] == data["expected"]["start_end"]
    assert drawn["point_count"] == data["expected"]["point_count"]


def test_a_route_needs_two_positions():
    assert geometry([]) is None
    assert geometry([[12.9716, 77.5946]]) is None
    assert geometry([[12.9716, 77.5946], [12.9716, 77.5946]]) is None


def test_a_pause_is_a_gap_not_a_straight_line():
    segments = split_gaps(clean(PAUSED), max_gap_m=1000.0)
    # 3 km of missing road between fixes 150 m apart is a hole, not a long step.
    assert len(segments) == 2
    assert [len(segment) for segment in segments] == [3, 2]
    assert len(geometry(PAUSED)["paths"]) == 2
    # The same points with a generous gap are one line, and it crosses the pause.
    assert len(geometry(PAUSED, max_gap_m=100000.0)["paths"]) == 1


def test_positions_that_are_not_positions_are_dropped():
    assert not usable([None, 1])
    assert not usable([True, 12.0])  # float(True) is 1.0; Number(true) is 1
    assert not usable(["", 12.0])
    assert not usable([91.0, 0.0])
    assert not usable([0.0, 181.0])
    assert not usable([0.0, 0.0])  # the null island a failed fix reports
    assert not usable([float("nan"), 12.0])
    assert not usable([1.0])
    assert usable([12.9716, 77.5946])

    noisy = [[float("nan"), 1.0], [12.9716, 77.5946], [12.9726, 77.5956], [0.0, 0.0]]
    assert geometry(noisy)["point_count"] == 2


def test_the_canvas_takes_the_shape_of_the_route_within_limits():
    # An out-and-back along one road is very wide and very short.
    flat = [[12.9716, 77.5946], [12.9716, 77.6946]]
    short = geometry(flat, min_height=120.0)
    assert short["height"] == 120.0

    # A square loop comes out square rather than letterboxed.
    square = [[12.97, 77.59], [12.97, 77.69], [13.07, 77.69], [13.07, 77.59], [12.97, 77.59]]
    assert 900.0 < geometry(square)["height"] <= 1200.0

    # A north-south line stops at the cap instead of becoming a column.
    tall = [[12.97, 77.59], [13.97, 77.59]]
    assert geometry(tall)["height"] == 1200.0


def test_the_distance_is_the_distance_travelled():
    # One degree of latitude is about 111 km.
    assert abs(haversine_m([12.0, 77.0], [13.0, 77.0]) - 111195.0) < 200.0
    assert geometry([[12.0, 77.0], [13.0, 77.0]])["distance_m"] > 111000.0


def test_the_document_is_a_document():
    drawn = geometry(PAUSED)
    svg = route_svg(drawn)
    assert svg.startswith("<svg ")
    assert svg.rstrip().endswith("</svg>")
    assert f'viewBox="{drawn["view_box"]}"' in svg
    assert svg.count("<path ") == 2
    assert 'role="img"' in svg
    # Nothing scriptable, whatever the label says.
    assert "<script" not in svg


def test_a_poster_needs_tracks_and_draws_one_path_each():
    assert poster_svg([]) is None
    assert poster_svg([[]]) is None
    poster = poster_svg([PAUSED, [[12.9716, 77.5946], [12.9816, 77.6046]]])
    assert poster is not None
    assert poster.count("<path ") == 3
    assert 'stroke-opacity="0.3"' in poster



def test_a_name_cannot_break_out_of_the_document():
    """The label is the activity's own name, so it is escaped, not trusted."""

    svg = route_svg(geometry(PAUSED), label='Route of "><script>alert(1)</script>')
    assert "<script" not in svg
    assert "&quot;&gt;&lt;script" in svg
