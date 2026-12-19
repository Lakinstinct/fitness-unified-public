# Closing the activity-screen gaps against Endurain

Written 17 December 2026, from `docs/ENDURAIN-PARITY.md` (both screens seen, same GPX). Nothing
here is built yet: it waits for his go.

## Stage 1: UI only, on data the server already returns

Average pace headline, visibility pill, edit, delete, share, gear, map zoom and fit.

- **Files.** `web/src/views/Activities.jsx` (the headline row, the kebab menu, the gear row),
  `web/src/components/TrackMap.jsx` (`zoomControl: true`, `scrollWheelZoom` inside the expand
  sheet only), `web/src/components/ActivitySheets.jsx` (new: rename/edit, delete confirm, share
  sheet), `web/src/lib/activity-geo.js` (pace formatting from `average_speed_mps`).
- **Server today.** `GET /api/v1/activities/{id}` already returns `average_speed_mps`,
  `visibility`, `distance_m`, `total_elapsed_time_s`; `PATCH /api/v1/activities/{id}` and
  `DELETE /api/v1/activities/{id}` are served and tested; `POST /api/v1/gear/{gear_id}/assign`
  and its DELETE are served. Nothing new is needed on the server.
- **Testing.** vitest for the pace formatting and the sheet state; one Playwright pass on a real
  import that edits the name, sets visibility, assigns gear, deletes and re-imports, with a
  screenshot at 390 and 1440; backend tests already cover the routes.
- **Effort.** A day, most of it in the sheets and the delete confirm.
- **Needs his word.** What "edit" means: rename only, or also type, gear and visibility. The
  server's PATCH accepts all four today.

## Stage 2: server work

The per-kilometre laps table (distance, time, pace, elevation, heart rate; strides only if we
start recording them) and the pace chart.

- **Files.** `backend/app/modules/activities/routes.py` (a `GET /activities/{id}/splits` that
  computes the table once, server-side), `backend/app/modules/activities/splits.py` (new, reusing
  the rule that is already in `web/src/lib/activity-geo.js`), `web/src/views/Activities.jsx` (the
  table and the pace chart), `web/src/lib/activity-geo.js` (kept as the offline path).
- **Server today.** The streams are stored per sample (`time`, `distance`, `altitude`, `speed`,
  `heart_rate`), so the numbers exist; the *table* does not. Strides are not recorded by any
  parser we have, so that column stays empty unless we add cadence to the GPX and FIT readers.
- **Testing.** Unit tests on the split rule against a synthetic stream with known splits, a
  backend test on the route with the fixture GPX, and the browser pass above extended to the
  table and the chart.
- **Effort.** Two days, half of it the pace chart in openGym's chart parts.
- **Dependency.** Stage 2 wants Stage 1's screen in place first; it is the same view.

## Stage 3: place name and owner line

The header line "BENGALURU, INDIA · 14 Dec 2026, 12:00 PM" and the owner's name.

- **Files.** `backend/app/modules/activities/geocode.py` (new: reverse lookup of the first
  position on import, cached per rounded coordinate), a migration adding `activities.place`, and
  `web/src/views/Activities.jsx` for the header.
- **Server today.** Nothing: the activity has no place field and nothing geocodes on import. The
  app already geocodes elsewhere (`web/src/lib/gym-places.js`, Photon then Nominatim), but a
  browser lookup cannot fill a stored field.
- **Testing.** A backend test with the geocoder stubbed (no network in tests), one live import in
  the browser to see the real answer, and a case with no positions at all (a treadmill run) that
  must show no place rather than a wrong one.
- **Effort.** A day, plus the rate-limit care: Nominatim asks for one request a second and a real
  user agent, so imports queue.
- **Needs his word.** Whether the place is stored at import (one lookup per activity, fixed for
  good) or looked up when the screen opens (always current, one request per view).

## Order

1 before 2 (same screen, and the table wants the header row settled), 3 is independent of both
and can go in parallel if he wants the header first.

## The climb number, before any of this

`docs/ELEVATION.md`: ours undercounts (28.8 m), Endurain's overcounts (63.1 m), and the balanced
answer for the same file is about 57 m. That is a parser change in
`backend/app/modules/activities/parsers/gpx.py` and a re-import to fix stored rows, so it wants
his word first.
