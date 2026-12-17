# The activity screen against Endurain's, 17 December 2026

Both screens were looked at, not read about: Endurain upstream at the commit this merge was pinned
to (`8ababe35321e32f7f9c8d847aec4880db61eec82`, 2026-12-07) running locally with the same GPX run
imported through its own upload route, and this app with the same file. Screenshots at 390 and
1440 for both, in `docs/screenshots/` after this branch lands and in `/downloads/shots/` now.

Endurain is not his instance: it is a build of the same source. Nothing here was closed.

## What Endurain's activity screen has that ours does not

1. **Average pace, as the headline.** Its three big numbers are Distance 7.28 km, Time 46:40 and
   Avg pace 6:25 min/km, with Elevation gain 63 m under them. Ours leads with Duration, Distance
   and Climb; pace appears only inside the splits, never as a number for the activity, and speed
   appears only while scrubbing. Its `average_speed_mps` is already stored on our side.
2. **A per-kilometre table with six columns.** Its Laps table gives each kilometre's distance,
   time, pace/speed, elevation, strides and heart rate. Ours has Splits with pace and time only.
   Elevation and heart rate per split are in our streams already; strides we do not record.
3. **Who and where.** Its header carries the owner's avatar and name, the sport as a pill with its
   own icon, a Private pill, and the place it happened ("BENGALURU, INDIA"). Ours says "Run ·
   Activity" and the date, with no owner, no visibility and no place name. We store `visibility`
   and we already geocode places elsewhere in the app.
4. **Edit, delete and share on the activity itself.** Its card has a kebab menu. Ours has no
   control that edits or deletes an activity, and no share. The server already serves
   `PATCH /api/v1/activities/{id}` and `DELETE /api/v1/activities/{id}`.
5. **Gear, on the activity.** "Gear — No gear assigned / Add gear". Our Gear screen exists and
   `POST /api/v1/gear/{id}/assign` is served, but nothing on the activity page offers it.
6. **Map controls.** Its map has +/− zoom and a fit control and fills the width of the page. Ours
   draws the route, the start and end and the kilometre markers, but with `zoomControl: false` and
   no scroll zoom: dragging and our Expand sheet are the only ways in.
7. **A pace chart** beside the elevation chart. Ours has elevation and, when the file carries it,
   heart rate.

## Where ours has something it does not

- The kilometre markers sit on the map itself; Endurain's table has no markers on the route.
- A scrub that reports speed and heart rate at a point on the route.
- Photos on the activity, and the "is this the same workout as one you logged?" link.

## The numbers disagree on the same file

Same GPX, both apps: distance 7.28 km against our 7.30 km, elevation gain 63 m against our 29 m,
elevation loss 70 m against our 28 m. Time and per-kilometre pace agree to the second. The climb
difference is the one worth a decision: our parser adds every step over 0.5 m
(`backend/app/modules/activities/parsers/gpx.py`), Endurain's evidently does something less
permissive. Two apps disagreeing by 34 m on the same file is the kind of thing a person notices.

## Cheap, and real work

- Cheap, because the server already does it: edit and delete on the activity (routes exist), gear
  on the activity (assign route exists), zoom and fit controls on the map (Leaflet options), a
  visibility pill (`visibility` is stored), and an average-pace headline (`average_speed_mps` is
  stored).
- Real work: the six-column laps table with strides and heart rate, the pace chart, and the place
  name in the header (a geocode on import, and what to do when a file has no position).
- A decision, not work: which climb number is right.

## How it was run

`/downloads/endurain-up.sh`: its backend on :8081 with its own database, its Vue frontend on :5174,
Python 3.13 from uv, `PYTHONPATH` spanning `backend/` and `backend/app/`, working directory
`backend/app/`, `ENVIRONMENT=development` for its CORS list, and `frontend/public/env.js` pointing
at the backend. The first account is made from its login screen with the setup token it prints.
Its upload needs `X-Client-Type: web` on the refresh and the bearer token on the upload:
`web/scripts/endurain-import.mjs` does both and screenshots the detail at both widths.
