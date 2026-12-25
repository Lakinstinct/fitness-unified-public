# Route graphic: what this version branch contains, and what was measured

Branch `v0.2-route-graphic` sits on `feat/route-graphic` at 795a373 and adds two
commits on top of it.

## What is in it

- The route graphic itself, already on `feat/route-graphic`: `backend/app/modules/visualisations/`
  (`routes.py`, `track.py`), the tests beside it, `shared/route-fixture.json`, and the
  front end in `web/src/lib/route-graphic.js`, `web/src/components/ActivityRoute.jsx`,
  `web/src/activity-route.css`, wired into `web/src/views/Activities.jsx`.
- `e30b083` files an imported GPX under the sport the file names, instead of "other".
- `7534621` pins today inside `tests/test_sharing_dashboard.py`, so its "this week"
  assertion stops failing once the calendar moves past the fixture's week.
- `216b72c` records in the README that the backend suite needs the dev extra
  (`pip install -e '.[dev]'`), which is what carries `garmin-fit-sdk`.

## What was measured, on 26 December 2026

Run against a real PostgreSQL 16.2 (embedded `pgserver`, nothing hosted, nothing paid):

- `tests/test_visualisations.py` - 7 passed, first execution of these tests anywhere.
- `tests/test_gpx_parser.py` - 6 passed; `tests/test_route_geometry.py` - 9 passed.
- Whole backend suite - 211 passed, 0 failed, 61 s.
- Web: `src/lib/route-graphic.test.js` and `src/components/ActivityRoute.test.jsx` -
  12 passed. The full web suite was **not** run to completion (one CPU), so nothing is
  claimed about the rest of it.
- One real output: a real Garmin GPX (3,861 points, 45.79 km as the app computes it)
  imported through `POST /api/v1/activities/import`, drawn by
  `GET /api/v1/visualisations/activities/{id}/route.svg`, and rendered on the app's own
  activity screen in Chrome with the app's own stylesheet.

## What is not proved

- No APK was built in this round and the app has not run on a phone.
- The route graphic's backend and the screen it draws on were exercised; the rest of the
  web suite, the Coach and the Android shell were not.
