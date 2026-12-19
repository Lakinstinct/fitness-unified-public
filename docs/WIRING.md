# Wiring audit, 17 December 2026

Branch `feat/strivue-wiring`, off `web/v0.1-foundation` at `e3ca8ed`, with `feat/warmup-flow`
merged in. Nothing merged to a default branch, nothing deployed.

## How the dead controls were found

1. Every `/api` path the web app calls, compared with every path the backend actually serves.
   `scripts/dev-audit.mjs` and `path-audit.py` are the two harnesses; the second is a one-off
   script kept outside the repository.
2. Every control on a screen clicked in real Chrome, counting requests, navigation and DOM
   change (`scripts/dev-clicks.mjs`).
3. Every route opened at 390, 820 and 1440 px with console errors and failed requests recorded
   (`scripts/dev-audit.mjs`).

All three run against a local stack: PostgreSQL, the real FastAPI backend on :3000 and the Vite
dev server on :5173, with one owner account and one GPX run imported through the real import
route. Nothing is mocked.

## Fixed here

- **Sign out everywhere was a 404.** `POST /api/logout/all` now ends every session the account has
  and drops the cookie (`store/useStore.js` `signOutAll`). Test: the session is dead afterwards.
- **The push check the client makes before subscribing was a 404.** `GET /api/push/status` answers
  `{subscribed, deviceId, devices}` for one endpoint, so a row filed under another device is sent
  again instead of the rest-timer alert going to every device on the account.
- **Turning the calendar feed off was a 404.** Settings sends `POST /api/calendar/revoke`; only
  `DELETE /api/calendar` was served. Both now answer, with a test.
- **The activity map drew nothing.** `TrackMap` created the Leaflet map in an effect that runs
  once, and drew from the `points` of the render that started it. Leaflet loads asynchronously,
  so when the track arrived first — the usual case against a local API — the map was created
  after the only draw that had data, and stayed blank. The first paint now reads the newest
  props (`paint` ref). Verified: route, seven kilometre markers and OpenStreetMap tiles render.
- **The activity page showed no elevation and no splits**, and its map had no markers. It now
  reads the `time`, `distance`, `altitude`, `speed` and `heart_rate` streams and draws the
  elevation profile, the climb, the splits and a scrub, from the stored samples only
  (`lib/activity-geo.js`, 14 tests).
- **The page asked for streams the file did not carry**, which logged a 404 for every missing
  one. It now asks only for the streams `activity.streams` lists.
- **The kilometre labels used Leaflet's default tooltip**, a white box that covered the line it
  labelled at phone width. `.km-tip` now has its own chip styling.
- **Admin → a member → free trainer was a 404.** `views/Admin.jsx` posted to
  `/api/admin/user/trainer`; the backend serves `/api/admin/users/trainer`. Path corrected.
- **Climb disagreed with the activity's own number** (74 m computed from the altitude stream
  against the 29 m the parser stored). The screen now shows the stored `elevation_gain_m` and
  `elevation_loss_m`, and computes from the stream only when a file has no stored totals.

## Still dead, with what is needed

Every path below is called by the app and answered 404 by the backend today. Grouped by what
it would take, cheapest first.

**A route the backend already has under another name** (fix in the app, minutes):
- none left after the trainer fix; the rest below are missing outright.

**A small backend route, model already present:**
- `/api/account/delete` — a member deleting their own account (`store/useStore.js:2214`).
  `/api/admin/user/delete` exists for an admin deleting someone else; the self-delete has to
  decide what happens to an owner account and to shared media, which is why it was left.
- `/api/login/password-reset` — the sign-in screen's reset link (`lib/api.js:527`). Needs a way to
  send the code: this instance has no mail transport configured.
- `/api/pair/create`, `/api/pair/redeem` — pairing the phone to the server
  (`components/Passkeys.jsx`, `lib/api.js`). The mobile shell's half is not built yet.

**A feature that is not started, so the entry point should not look alive:**
- `/api/shared*`, `/api/shared/media/*` — sharing, the inbox and what a connection sees
  (`lib/shared-api.js`). `docs/PARITY.md` lists this as not started; the screens exist and 404.
- `/api/integrations*` (nine paths) — the webhooks/Strava/WebDAV/Hevy cards in
  `views/Integrations.jsx` and the Modules switch.
- `/api/admin/gyms`, `/api/admin/gyms/new`, `/api/admin/gyms/staff`, `/api/admin/gyms/update`,
  `/api/admin/shared` — admin gyms and staff, not started.
- `/api/watch/*` — the watch relay (`lib/watch-relay.js`), which exists on
  `phase2/slice-a-watch-relay`, not on this branch.
- `/api/admin/coach*`, `/api/coach/*` — served only when `FU_COACH_URL` is set; with no Coach the
  screens are already hidden by `isOn(S, 'coach')`. This is correct, not dead.
- `/api/media/` — called with no hash after it (`components/TrainerPhotos.jsx`,
  `lib/media-sync.js`); the route is `/api/media/{hash}`, so this is a caller bug, not a missing
  route.

## Closed since the first pass

- **The rest-timer push.** `POST /api/push/rest-timer` books a push for the end of a rest, one
  timer per device, and `/rest-timer/cancel` drops it. Verified by booking two seconds against a
  subscribed device and watching the send attempt happen. It lives in the API process, so a
  restart loses a pending timer and a second worker would not see it: the durable version is a
  row polled by a worker, the same shape `import_jobs` already has.
- **The entry points of features this server does not serve** are gone rather than left looking
  alive. `web/src/lib/build-caps.js` now carries `SERVER_MISSING_MODULES = ['integrations', 'watch']`,
  set before the first frame, so their Settings rows, Modules switches, cards and search hits are
  not drawn and the watch relay is never started. Verified: neither word appears on Home or on
  Settings → Modules, and no `/api/watch/*` request is made. The honest fix is a capability list
  the server publishes; this is a stand-in and says so in the file.
- **Admin → gyms** hid itself when `/api/admin/gyms` answers 404, instead of showing a heading, a
  create button and role controls that cannot work.
- **A conditional `use()`** in `web/src/components/LazyView.jsx` warned on every screen opened for
  the first time. Replaced with a state flag; the warning is gone on eight routes and the suites
  that cover it pass.
- **Community and sharing** turned out not to be dead: `views/Library.jsx` asks `libraryOn` from
  the server's config first, and `views/Community.jsx` says "This server has no community
  library" rather than failing. Nothing to change there.

## Not yet verified

- The warm-up flow plays: with the first-run sheet cleared, tapping "Jumping jacks" sets the card
  to playing, the Lottie player draws inside it, and over a 5 s sample the page held 60 fps
  (mean 16.67 ms, p95 16.7 ms, worst 16.8 ms, no frame over 34 ms). Screenshot at 390 px.
- The activity page was inspected at 390 and 1440 px; 820 px is captured but not yet looked at.
- `scripts/dev-warmup.mjs` is the harness for the first point: it clears the sheet, taps a move,
  and measures the frames.
