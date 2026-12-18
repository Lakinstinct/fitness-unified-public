# Parity checklist

Every feature area of both upstreams, with the status in this repository.
`done` means it exists, is wired to the real database and is covered by a test.
`partial` means something real works and something a user would notice does not.
`not started` means nothing works yet, whatever the schema suggests.

Last updated: 2026-12-16, after the account/admin routes, the cardio recorder, the
phone's server sign-in, the open picture set and Garmin.

## How the merge is built, in one paragraph

`web/` is openGym's own React front end, vendored unmodified. It talks to `/api`,
which this backend serves as a compatibility layer: openGym keeps a profile's whole
plan and history in one document, so `/api/data` stores that document in
PostgreSQL and its screens run exactly as they do against openGym's own server.
Everything the merge adds lives on `/api/v1`, the relational API (activities,
imports, sync, health). That is why most openGym features are "done" without a
line of new UI: they are openGym's screens, running.

## openGym — the app itself

| Area | Status | Note |
| --- | --- | --- |
| Every openGym screen (home, plan, workout, rest timer, stats, history, exercises, library, measurements, settings, modules, backup, import, i18n, widgets hooks) | done | openGym's own files, unmodified, running against `/api`. Proven in a browser; not yet on a device |
| The profile document, revisions, `PUT /api/data`, `/api/data/rev` | done | `opengym_states`, one row per profile, revision bumped on write |
| Sign in with a password, sign up, sign out, `/api/me`, `/api/config` | done | `fu_session` cookie, Argon2id |
| Settings → password (set, change, sign out everywhere else) | done | Current password proves the change; removal refused because no passkey exists to replace it |
| Settings → e-mail address | done | Set, proven, cleared; signs in by address |
| Settings → API tokens | done | openGym's scoped tokens on `api_keys`, secret shown once, expiry honoured |
| Admin dashboard: users, counts, last sync | done | One row per profile, read from the stored document |
| Admin: disable, delete, role, owner transfer, recovery and reset codes | done | openGym's guards: an admin cannot be disabled, the owner cannot be deleted, only the owner appoints admins |
| Admin: invite-only signup | done | `FU_INVITE_ONLY`; the first account bootstraps the instance |
| Admin: activity log, clear | done | `opengym_audit`, paged by id |
| Passkeys (WebAuthn) | done | openGym's own contract: `/api/register/options`, `/api/register/verify`, `/api/login/options`, `/api/login/verify` and the account's passkey list, add, rename and remove, with the credential checked against the origin and relying party of the request. 7 tests. Not usable in the phone shell, where a WebView at `https://localhost` cannot mint a credential for the server's relying party - see the row below |
| Coach (LLM chat, plans, reviews) | partial | openGym's own coach module runs unchanged as `coach/` (21 routes) behind a secret, proxied by the backend after it resolves the session; the provider is a local Ollama model. Tested through the proxy and against the real service; not yet exercised with a live model |
| Push notifications | done | Web Push with VAPID keys this server generates and keeps (`/api/push/public-key`, `subscribe`, `unsubscribe`, `test`). A dead subscription (404/410) is removed rather than retried, and an endpoint cannot be re-filed under another profile. 6 tests |
| OIDC / SSO | done | A client for any standard provider: discovery, authorization code with PKCE and nonce, id_token verified against the provider's own JWKS, link by subject then by verified e-mail, first account owns the instance. `/api/oidc/start`, `/api/oidc/callback`, link/unlink from Settings (refused when the provider is the only way in), and the admin panel's state and check. `/api/config` advertises it so openGym's SSO button appears. 5 tests against a stub provider that really signs its tokens |
| The phone's provider sign-in | done | `mode=app` on `/api/oidc/start` (the return address checked against a fixed list before anything else, the app's PKCE challenge carried, a one-time code), the callback coming back on `opengym://oidc`, and `POST /api/oidc/app/redeem` trading code and verifier for an API token. 4 tests against a provider that really signs its tokens |
| Sign in with an e-mail address as well as a name | done | `/api/v1/auth/login` takes either in the same field, case-insensitively (openGym identifies by name, Endurain by address), and `/api/login/password` does the same for openGym's own screen. `users.email` is optional at registration, so an account without one still signs in by name |
| Sharing, trainer, community, inbox | not started | Endurain-side social features on `/api/sharing*`, `/api/trainer`, `/api/shared/`. openGym's screens exist and 404 today |
| Calendar feed (.ics) | done | `/api/calendar` switches it on, changes what it shows and renews the address; `/api/calendar.ics?token=` answers without a session. The plan becomes weekly recurring events, finished sessions appear when the profile asks. 7 tests |
| Custom exercise media upload | done | `/api/media/{hash}` PUT/GET, `missing`, `sweep`: the hash is checked against the bytes, the type is read from the file's magic bytes, a file is only ever the owner's, and a sweep never runs on a document it cannot read. 8 tests |
| Admin: gyms, staff, OIDC providers | not started | Server-side multi-gym administration |
| Barcode/QR, NFC, watch, widgets | Android agent's half | Native plugins ported; SPA wiring where a screen needs it |

## openGym — exercise media

| Item | Status | Note |
| --- | --- | --- |
| Catalogue text (names, body part, equipment, target, muscles, instructions) | done | 5,632 exercises seeded; openGym's text is AGPL, so it travels |
| An openly licensed picture set | done | Everkinetic, CC BY-SA 4.0: 140 catalogue exercises staged at 480 px, `scripts/catalogue/stage-open-media.mjs`, attribution in `NOTICE.md` |
| openGym's own 180 px stills and animations | done, not committed | Fetched at build time under openGym's non-commercial-fork allowance; never in the repository |
| Full illustration of the catalogue | partial, by licence | 140 of 5,632 from the open set; the rest shows an empty frame unless the fetched set is present. Written down in `docs/media/README.md` |

## Endurain — activities

| Feature | Status | Note |
| --- | --- | --- |
| FIT import with sets | done | Weights, reps, a 0 kg set, all round-tripped |
| GPX and TCX import | done | Distance, elevation, lat/lng, heart-rate streams, laps |
| Multipart upload, `202`, `content-location`, `retry-after` | done | |
| `Idempotency-Key` as an RFC 9651 quoted string | done | A bare value is refused with `400` |
| Duplicate file is a no-op | done | Content hash per user |
| Activity list and detail with sets, laps, streams and a heart-rate chart | done | `views/Activities.jsx`, openGym's Row/Button/Chart, reached from History |
| Recording a run on the phone | partial | Native recorder in place; the SPA half is done (`lib/cardio.js`, `views/Record.jsx`): start/pause/resume/finish, GPX 1.1 with heart rate, the upload queue with retry, and recovery from the spool file. Auto-pause is ported from Endurain's own detector, held to its shared test vectors (12 tests) and wired to the screen, which says "Auto-paused" when the phone paused it rather than the user. Its switches are Settings → Recording (`views/RecorderSettings.jsx`, `lib/recorder-settings.js`): auto-pause and how long you have to stand still, the spoken announcements with their interval, pace or speed and a preview, and the start countdown; every change is saved as it is made and handed to the recorder when a recording starts. Not run on a phone yet, so none of it is proven |
| Heart-rate strap | partial | Standard profile through the native plugin; the screen scans, connects and shows bpm. Not run on a phone yet |
| Live map while recording | done | `views/Record.jsx` drains the service's points each second and draws them on `components/TrackMap.jsx`, following the newest point without re-fitting, beside the numbers. Code and build only: the plugin that produces the points runs on a phone, so this is not yet seen moving on a device |
| Activity metrics beyond distance, speed, HR, power, calories | not started | No pace, normalized power or training load |
| Static map thumbnails | done | The activity's own page draws its track from the `latlng` stream on OpenStreetMap tiles through Leaflet, dark-mode filtered like openGym's own map, with the start and end marked. Screenshot in docs/screenshots/activity-track-map.png |
| Activity photos | done | `activities.media` holds references into the media store, `POST/DELETE /activities/{id}/media` attach and detach them (a file that is not in the store cannot be referenced, and only images), and the activity page shows a grid with an add button. Screenshot in docs/screenshots/activity-photos.png |
| Garmin Connect sync | partial | `garminconnect` (MIT) through the user's own account, MFA included; `python -m app.scripts.garmin_import`. A command today, not a schedule and not a settings screen. Not run against a real account |
| Strava sync | not started | Substitute decided: import Strava's own bulk export (free, no API app), which the FIT/GPX/TCX importer already reads |
| Gear | done | `gear` + `activity_gear`, CRUD, assign an activity, distance counted from the activities attributed to it (never stored, so an edit cannot leave a wrong total), wear against what it was bought for. `views/Gear.jsx` in openGym's parts, reached from Settings. 4 tests, verified in a browser |
| Goals | done | `goals` with a metric (distance, time, sessions, climb), a period (week, month, year) and a target; progress is counted from the activities inside the current period, so an edited activity cannot leave a stale total. `views/Goals.jsx` in openGym's parts, reached from Settings. 4 tests, verified in a browser |
| Health metrics | covered by openGym | openGym's measurements screen records weight, body fat and the circumference fields Endurain does, and `views/Health.jsx` presents what Health Connect holds (steps, sleep, resting heart rate, HRV, body composition, basal rate) with the contract's three states |
| Followers and notifications | not started | Endurain's social graph and event feed. Both need a decision first — who may see what, and what an event is — because openGym's own sharing is per-grant with a consent text and a log, and a follower model next to it would be a second, weaker privacy rule |
| Merged timeline (a logged workout and an imported file of the same workout) | partial | The link exists, is tested and is offered in the UI: `activities.session_id`, candidates within two hours, one activity per session, undoable, and an activity's own screen asks "Is this the same workout as one you logged?" with the candidates listed. `GET /api/v1/stats/summary` counts a linked pair once (3 tests); openGym's own stats and streaks still read the session side only and are labelled as such, and openGym's History does not yet show the pair as one row |

## Endurain — accounts

| Feature | Status | Note |
| --- | --- | --- |
| Password sign-in with `next_step` | done | `tokens` and `exchange`; `mfa` and `password_change` are not implemented |
| PKCE mobile sign-in and exchange | done | Tested, including a wrong verifier |
| Refresh rotation and reuse detection | done | A replayed token ends the session |
| `X-Device-Id`, origin check on cookie routes | done | |
| The phone's sign-in screen | done | `views/Connect.jsx` at `/server`: address, connect check, PKCE, tokens in secure storage. Proven in a browser only as its honest fallback; not run on a phone |
| `GET /public/server-settings` | done | Public, database-free, so a phone can tell a server of ours from anything else |
| MFA (TOTP, backup codes) | not started | |
| SSO / OIDC | not started | Same substitute as openGym's |
| API key scopes enforced per route | partial | Keys work; scopes are recorded, not enforced |
| Health data screens | partial | `views/Health.jsx` presents what openGym's own reader keeps, with the contract's three states. Health Connect itself is the Android agent's plugin; not run on a phone |
| Backup / restore of the whole instance | not started | |

## Screens: openGym's own, or assembled from openGym's parts

The rule is that a screen openGym has is openGym's screen. "openGym" means the
file is openGym's own and unmodified. "Assembled" means a screen for a feature
openGym does not have, built from openGym's components, tokens and layout rules.

| Screen | Source | Status |
| --- | --- | --- |
| Sign in, home, plan, routine editing, workout, rest timer, stats, history, exercises, library, measurements, settings, modules, admin, API tokens | openGym, its own views | running |
| Activity list and detail | assembled, `views/Activities.jsx` | running |
| Activity import | assembled, in the Activities header | running |
| Record a run | assembled, `views/Record.jsx` | running, honest fallback in a browser |
| Health | assembled, `views/Health.jsx` | running, honest fallback in a browser |
| Server sign-in | assembled, `views/Connect.jsx` | running, honest fallback in a browser |
| Gear, goals | assembled, `views/Gear.jsx` and `views/Goals.jsx` | done, 4 tests each: `backend/app/modules/gear/`, `backend/app/modules/goals/` |
| Followers, community, coach | assembled or openGym's, not built | not started |

## What the next milestone should take, in this order

1. Passkeys, so openGym's sign-in screen has no dead button.
2. The remaining openGym `/api` routes with their substitutes: coach on Ollama,
   push on VAPID, OIDC against a self-hosted provider, the calendar feed, media
   uploads, and the sharing/trainer routes as ordinary endpoints.
3. Endurain's own models and screens: gear, goals, health metrics, followers.
4. Reconcile a logged workout and an imported strength activity into one
   timeline, which is the first genuinely new design decision in the merge.
5. A device run: nothing in the phone half is proven until it has run on his
   phone.
| Sharing with a trainer | partial | The lifecycle is built and tested for a trainer without a gym: codes (hash only, single use, expiry), a pending request the trainer answers, per-category scopes, a versioned consent record, the member's log and export, and pausing when the trainer role goes. 15 tests. The trainer's read side is in: `GET /api/trainer/members` and `/member` project the member's document through their grant, category by category, checked against upstream's own `projections.js` (4 tests), with every look written to the member's log. Not done: the photo endpoint, the write side, suggestions and comments, the SPA screens and the `trainers` flag (phase 3), and gyms (phase 4) |

## Open product questions, waiting on the user

These are not gaps in the work. They are places where doing more would trade against
a rule he set, so the decision is his and nothing here is acted on until he makes it.

1. **A decluttered home page.** openGym's author suggested it while talking to him:
   the home screen carries a lot of entries, and fewer, clearer main actions would
   feel calmer. It is recorded here rather than done because it trades directly
   against the 100% parity rule - openGym's home screen is openGym's design, and
   simplifying it means deliberately diverging from it. If he wants it, the work is
   a reordering and hiding of entries in `views/Home.jsx` behind a setting, so the
   parity build stays available and the quieter one is a choice rather than a
   replacement.
