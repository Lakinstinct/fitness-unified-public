# Parity checklist

Every feature area of both upstreams, with the status in this repository.
`done` means it exists, is wired to the real database and is covered by a test.
`partial` means something real works and something a user would notice does not.
`not started` means nothing works yet, whatever the schema suggests.

Last updated: 2026-12-15, after milestone `web/v0.1-foundation`.

## openGym — planning

| Feature | Status | Note |
| --- | --- | --- |
| Exercise library (5,600+ exercises, search) | done | 5,632 seeded from openGym's catalogue files; search, body-part and equipment filters |
| Browse by muscle / body map | not started | Data is there (`body_part`, `target`, `secondary_muscles`); the body map is UI |
| Animated exercise demos | not started, by licence | openGym's media is licensed to openGym alone; not redistributable here |
| Starter plans (PPL, Upper/Lower, Full Body, 5×5) | not started | The routine model supports them; no seed presets yet |
| Routine per weekday | done | `routine_days.weekday` |
| Rotation schedule (A, B, C, A…) | done | `routines.schedule = "rotation"`, resolved in `/training/today` |
| Move a session to another day | not started | |
| Week starts Monday or Sunday | partial | Stored on the user (`week_start`); the UI reads it, the resolver uses ISO weekdays |
| Supersets | partial | `superset_group` is stored; the workout screen does not pair them yet |
| Warm-up, drop and rest-pause sets | done | `workout_sets.set_type` |
| Timed exercises (planks, carries) | partial | `duration_seconds` is stored and logged; no timer UI |
| Rest time per exercise | partial | Stored on the routine slot; no rest timer in the app |
| Planned deloads | not started | |
| Your own exercises | done | `POST /exercises`, `is_custom` |
| Your own exercise media | not started | |

## openGym — training

| Feature | Status | Note |
| --- | --- | --- |
| Start today's session from the plan | done | `POST /training/sessions` with `routine_day_id` |
| Log sets with weight and reps | done | The core write path, tested |
| Weight pre-filled from last time | not started | |
| Rest timer | not started | |
| PR detection | not started | |
| RIR / RPE effort column | partial | Stored and accepted on every set; the UI does not colour it |
| Plate math per gym | not started | |
| Bodyweight exercises (0 kg, dip belt) | done | `is_bodyweight`, `added_weight_kg`; tested with a 0 kg set |
| Per-side reps | not started | |
| Swipe to delete or copy a set | not started | Deletion exists through the API; the gesture does not |
| Backup exercise swap | not started | |
| Live session volume | done | Shown while logging; computed on finish |
| Session notes, feeling, RPE | partial | Stored; feeling and RPE are on the API, not the screen |
| Edit a saved workout afterwards | partial | Sets can be patched and deleted; the screen has no editor |

## openGym — progress

| Feature | Status | Note |
| --- | --- | --- |
| Progression rules (linear, Greyskull, double progression) | not started | |
| Estimated 1RM and its curve | not started | |
| Structural balance ratios | not started | |
| Muscle map (volume, recovery, neglect) | not started | |
| Body-weight chart against a goal | not started | `users.body_weight_kg` exists |
| Lifts as a percentage of body weight | not started | |
| Running total of everything lifted | partial | Per session only |

## openGym — accounts, data, phone

| Feature | Status | Note |
| --- | --- | --- |
| Passkeys | not started | |
| Password sign-in | done | Argon2id |
| Two devices merging field by field | partial | `ETag`/`If-Match` gives detection and a 412, not an automatic merge |
| Import from FitNotes, Strong, Hevy, Anneal | not started | |
| Export (CSV, JSON, PDF) | not started | |
| Share a plan as a file | not started | |
| Admin dashboard, invite-only signup | not started | First account is admin; nothing else |
| 27 languages, RTL | not started | |
| iOS / Android apps | in progress, other agent | Capacitor shell in `android/` |
| Apple Watch app, widgets, Live Activity | not started | |
| Gym reminder by location | not started | |
| AI coach | not started | |
| MCP server | not started | |
| Integrations (Apple Health, Health Connect) | not started | |
| Modules on/off | not started | |
| Webhooks | not started | |

## Endurain — activities

| Feature | Status | Note |
| --- | --- | --- |
| FIT import with sets | done | Field mapping matches Endurain's parser; 9 active sets round-tripped with weights, reps and a 0 kg set |
| GPX import | done | Distance, elevation, lat/lng and heart-rate streams |
| TCX import | done | Laps, trackpoints, heart rate |
| Multipart upload, `202`, `content-location`, `retry-after` | done | |
| `Idempotency-Key` as an RFC 9651 quoted string | done | A bare value is refused with `400`, as Endurain does |
| Duplicate file is a no-op | done | Content hash per user |
| Laps | done | Stored and shown |
| Streams | partial | Stored, listed, readable per series; no chart and no map |
| Workout steps | partial | Stored; not shown |
| Activity edit (name, description, visibility, notes) | done | |
| Activity delete | done | Soft delete, so a client can sync it |
| Computed metrics (pace, normalized power, training load) | partial | Distance, speeds, HR, power and calories only |
| Static map thumbnails | not started | |
| Activity media (photos) | not started | |
| Activity import queue with retries | partial | Durable job rows and background execution; no worker, no retry backoff |
| Strava sync | not started | |
| Garmin Connect sync | not started | |

## Endurain — accounts, social, health

| Feature | Status | Note |
| --- | --- | --- |
| Password sign-in with `next_step` | done | `tokens` and `exchange`; `mfa` and `password_change` are not implemented |
| PKCE mobile sign-in and exchange | done | Tested, including a wrong verifier |
| Refresh rotation and reuse detection | done | A replayed token ends the session |
| `X-Device-Id` | done | Accepted, minted when absent, stored per account |
| Origin check on the cookie routes | done | Foreign origin is `403` |
| MFA (TOTP, backup codes) | not started | |
| SSO / OIDC | not started | |
| API keys with scopes | partial | Keys are minted and work; scopes are recorded but not enforced per route |
| Server settings | not started | |
| User management, sign-up tokens | not started | |
| Followers, visibility, sharing | partial | `visibility` is stored per activity; nothing reads it |
| Gear and gear components | not started | |
| Health metrics, sleep scoring | not started | |
| Goals | not started | |
| Notifications | not started | |
| WebSocket updates | not started | |
| Backup / restore of the whole instance | not started | |
| Import of Endurain's own export | not started | |

## Screens: openGym's own, or assembled from openGym's parts

The rule is that a screen openGym has is openGym's screen. This table says, per
screen, which it is. "openGym" means the file is openGym's own and unmodified.
"Assembled" means a screen for a feature openGym does not have, built from
openGym's components, tokens and layout rules.

| Screen | Source | Status |
| --- | --- | --- |
| Sign in (passkey, password, code from another device) | openGym, `views/Login.jsx` | running |
| Home (today, week strip, streak, check-in, body weight) | openGym, `views/Home.jsx` | running |
| Plan and routine editing | openGym, `views/Plan.jsx`, `RoutineEdit.jsx` | running |
| Workout logging and rest timer | openGym, `FocusView.jsx` and its components | running |
| Stats, history, exercises, library, measurements | openGym, its views | running |
| Settings, modules, integrations, API tokens | openGym, its views | running |
| Activity list, activity detail (sets, laps, streams) | assembled | running, `web/src/views/Activities.jsx`, reached from History |
| Activity import (FIT, GPX, TCX) | assembled | running, from the Activities header |
| Gear, goals, health and sleep, followers | assembled | not started |

The assembled screens currently exist only as API endpoints under `/api/v1`;
their UI is the next milestone. When they are built, they go into openGym's
navigation and use its components, so the app keeps one look.

## What the next milestone should take

1. Port openGym's Plan screen and workout screen from its React source into
   `web/`, so the training side looks and behaves like openGym rather than like
   a smaller version of it.
2. Reconcile a logged workout and an imported strength activity into one
   timeline, which is the first genuinely new design decision in the merge.
3. Charts and a map for activity streams.
4. Passkeys and MFA, which are the two auth gaps a real user hits.
