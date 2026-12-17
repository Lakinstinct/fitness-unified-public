# The activity screen against Endurain's, 17 December 2026

Nothing here is a claim about Endurain's activity **detail** screen: that one has not been seen yet.
What follows is what was actually looked at, and what is still needed.

## How Endurain was run

Upstream Endurain at the commit this merge was pinned to, `8ababe35321e32f7f9c8d847aec4880db61eec82`
(2026-12-07, `docs/ARCHITECTURE.md` line 153), not today's HEAD. Its own backend on :8081 with its
own database, its Vue frontend on :5174. Not his instance: a build of the same source.

What it took, since the docs do not say: Python 3.13 (a uv-installed interpreter and venv; the box
has 3.10), `PYTHONPATH` spanning both `backend/` and `backend/app/`, a working directory of
`backend/app/` so the startup migration finds `alembic.ini`, `ENVIRONMENT=development` so its CORS
list carries the dev server's origin, and `frontend/public/env.js` pointing at the backend. The
first account is made from its own login screen with the setup token it prints to its log; sign-up
itself is off in `server_settings.signup_enabled`.

`/downloads/endurain-up.sh` starts the whole thing, and `web/scripts/endurain-*.mjs` are the
harnesses that drive it.

## Seen on its own screens

The activities list, logged in, at 1440 and 390 (`/downloads/shots/end-list-1440.png`,
`end-detail-390.png` was taken on the empty list after the viewport change):

- Columns a person can sort by: Date, Name, Type, Location, Distance, Duration, Pace / Speed,
  Elevation, Calories, Avg heart rate.
- Filters: Activity type, From, To.
- Empty state: "No activities yet. Import a workout file or connect Strava or Garmin Connect to
  see your activities here."
- Its navigation at 390: Home, Gear, Health, Alerts, Menu.

Ours, same width: one row per activity with type, date, distance and duration, a count ("1
imported"), no column set, no type or date filters, no sort control.

## Not yet seen

- Endurain's activity **detail** screen: fields, route, elevation, splits, pace and speed, map
  controls, edit and delete, sharing. No activity has been imported into it yet.
- The import itself: `POST /api/v1/activities/upload` needs a bearer token, and its
  `POST /api/v1/auth/refresh` refuses the browser's cookie without the body or header shape the
  web client sends. Next step is to drive its own import control in the UI rather than guess the
  API, or to read `frontend/src/features/auth/services` for the exact refresh call.
