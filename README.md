# Fitness Unified

One self-hosted app for training and activity tracking: the training side of
[openGym](https://github.com/DuarteSantos8/openGym) and the activity side of
[Endurain](https://github.com/endurain-project/endurain) in a single web app,
with a single Android shell that loads the same front end.

**Status: early foundation, not parity.** This round built the spine end to
end and proved it with tests. Read [docs/PARITY.md](docs/PARITY.md) for exactly
what works, what is partial and what has not been started. Nothing here is a
mock: every screen reads and writes a real PostgreSQL database through the real
API, and every activity shown was parsed from a real file.

- [What works today](#what-works-today)
- [What does not work yet](#what-does-not-work-yet)
- [Run it on Windows with Docker](#run-it-on-windows-with-docker)
- [Licence and notices](#licence-and-notices)

## What works today

Verified by the test suite in `backend/tests` against a real PostgreSQL
database, and by the screenshots in `docs/screenshots`.

- **Accounts and sign-in.** Register, sign in, and two client kinds with the
  same contract Endurain documents: a browser gets its access token in the body
  and its refresh token in an httpOnly `SameSite=Strict` cookie, and the cookie
  routes check `Origin`; a phone signs in with PKCE (`S256`) and exchanges its
  session for tokens in the body. Refresh tokens rotate, and a replayed token
  ends the session. Scoped API keys work as an alternative credential.
- **Exercise catalogue.** 5,632 exercises seeded from openGym's own catalogue
  files: name, body part, equipment, target muscle, secondary muscles,
  category, description and instructions. Searchable and filterable, plus your
  own custom exercises.
- **Routines.** A routine holds days; a day holds ordered exercises with target
  sets, target reps and rest. Weekday schedules and openGym's rotation mode both
  resolve, so `GET /training/today` answers "Upper, 3 exercises" or "rest day".
- **Logging a workout.** Start a session, log each set with weight, reps, RIR or
  RPE and a set type (normal, warm-up, drop set, rest-pause, failure), including
  bodyweight sets. Finishing computes total volume.
- **Activity import.** Upload a `.fit`, `.gpx` or `.tcx` file. A strength FIT
  keeps its sets: exercise, weight and reps survive the round trip, including a
  0 kg bodyweight set. Laps and streams are stored. A repeat upload of the same
  file is a no-op, and an `Idempotency-Key` returns the first job.
- **Activities.** List, open, rename, re-scope visibility and delete. The
  activity page shows duration, distance, heart rate, calories, the sets table
  and the laps.
- **Sync for an offline client.** Every syncable row carries `updated_at` and
  `deleted_at`, reads carry an `ETag`, writes accept `If-Match` and answer
  `412` on a stale write, and `GET /sync/changes?since=` returns what moved.

## What does not work yet

The honest short list, in the order it hurts:

- The web app has four screens (Today, Activities, Activity detail, Settings).
  openGym's other screens (Plan editor, Progress, body maps, plate math, rest
  timer, PR detection, 1RM curves) are not ported yet.
- Nothing from Endurain's social and analytics side exists: followers, goals,
  gear, health and sleep metrics, notifications, Strava and Garmin Connect sync.
- Passkeys, SSO, MFA and the admin dashboard are not built. Password sign-in and
  API keys are.
- No exercise media. openGym's animations are licensed to openGym alone and are
  deliberately not redistributed here; see [NOTICE.md](NOTICE.md).
- The Android shell in `android/` is a contract, not an app: the Capacitor
  project itself is the other agent's work.
- Import of openGym's own exports (FitNotes, Strong, Hevy) and of Endurain's
  backup format is not built.

## What the Android build is, and is not

The APK from CI is openGym's own front end inside this project's shell, running
openGym's **local-only** mode: no server, no account, everything on the phone. It
is a real app - plan, workouts, history, body weight, all of it - and it is the
right first install to check on a phone.

What it does **not** have yet is the merged backend behind it. The activity side
of this project (import of FIT, GPX and TCX, the sets and laps, the sync
endpoints) lives under `/api/v1` on the server, and the phone has no sign-in for
that server yet: the mobile sign-in is specified in
`docs/mobile/mobile-signin-spec.md` and is the next piece of work. So a missing
activity, or an empty Activities screen, on the phone is **not built yet**, not
broken.

The web app is the other way round: open it at `http://localhost:8090` and the
merged backend is behind it, because the server serves both the app and the API.

## Run it on Windows with Docker

Docker Desktop is the only requirement; nothing here needs a paid service.

```powershell
cd C:\path\to\fitness-unified
copy .env.example .env
docker compose up --build
```

Then open <http://localhost:8090>. The first account you create is the
administrator. Data lives in the `pgdata` volume.

To load the exercise catalogue the first time, run the seed once inside the
container:

```powershell
docker compose exec api python -m app.scripts.seed_exercises --catalogue /catalogue
```

`/catalogue` is a read-only mount of openGym's `catalogue/exercises` folder; set
`OPENGYM_CATALOGUE` in `.env` to point at your clone.

## Licence and notices

This project is **AGPL-3.0-or-later**, because both upstreams are AGPL-3.0.
That is not decoration: if you ever run this as a service other people use, the
AGPL requires you to offer those users the source of the version they are
using. A private repository does not satisfy that; a running service does.

The Endurain name and logo are a trademark of João Vitória Silva and are **not**
used here. openGym's exercise media is licensed to openGym alone and is not
included. See [NOTICE.md](NOTICE.md) for the full attribution.
