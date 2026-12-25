<div align="center">

# Fitness Unified

**One self-hosted app for training and activity tracking.**
openGym's training app and Endurain's activity tracker, in one web app and one Android app.

[![FastAPI · PostgreSQL 16](https://img.shields.io/badge/backend-FastAPI%20%C2%B7%20PostgreSQL%2016-3776ab)](backend)
[![React 19 · Vite](https://img.shields.io/badge/frontend-React%2019%20%C2%B7%20Vite-61dafb)](web)
[![Capacitor 8 · Gradle](https://img.shields.io/badge/android-Capacitor%208%20%C2%B7%20Gradle-3ddc84)](mobile)
[![android-debug](https://github.com/Lakinstinct/fitness-unified-public/actions/workflows/android.yml/badge.svg?branch=web%2Fv0.1-foundation)](https://github.com/Lakinstinct/fitness-unified-public/actions/workflows/android.yml)

[Download the app](#install-the-android-app) · [Run it](#run-it-with-docker) · [What works](#what-works-today) · [Docs](#documentation)

</div>

<img align="right" width="300" src="docs/screenshots/activity-detail-route.png" alt="An activity's detail page: duration, distance, heart rate, climb, average pace, and the recorded route on a map">

## A run, recorded on the phone, read back on the map

Start a run, put the phone in your pocket. The native recorder keeps GPS coming with the
screen off, and the run comes back as an activity with its route, distance, heart rate
and pace. The strength side lives in the same app: openGym's own workout screens, sets
logged against the exercise you are on, a rest timer between them. The recorder is
built and the app builds in CI, but no run has happened on a physical device yet.

Nothing here is a mock. Every screen reads and writes a real PostgreSQL database through
the real API, every activity was parsed from a real file, and every test runs against a
real database rather than a fixture.

<br clear="right">

## What is different about it

**The training app is openGym's own.** `web/` is openGym's React front end, vendored
unmodified. The plan, the workout screen, the rest timer, the exercise library, the body
maps, the translations, all openGym's files, so the training side behaves exactly as
openGym does rather than like a lookalike rebuilt from screenshots.

**The activity tracker is Endurain's.** Its FIT, GPX and TCX import with sets, laps and
streams; its activity, gear and goal model; its relational shape, carried onto one
PostgreSQL database.

**One of each, not two of everything.** One server, one database, one login, one app on
the phone.

## Why it is more efficient

| Running openGym and Endurain side by side | Here |
| --- | --- |
| Two servers, two logins, two things to back up | One compose file, one login, one database |
| openGym keeps a profile in JSON files | PostgreSQL with migrations, so sets, laps and streams have constraints and indexes |
| A file imported twice is a file imported twice | `Idempotency-Key` and a content hash make a re-upload a no-op |
| A client re-reads everything to find what changed | `updated_at`, `deleted_at`, `ETag` and `If-Match` with `412` on a stale write, and `GET /sync/changes?since=` |
| A subscription and an account somewhere | No account, no subscription: push keys the server generates itself, and the Coach on a local Ollama model |

## Screens

<table>
  <tr>
    <td width="50%" align="center"><img width="330" src="docs/screenshots/warmup-grid.png" alt="The warm-up screen: six exercise cards with animated previews, hip opener, jumping jacks, squat reach, lunge, shoulder stretch and inchworm"></td>
    <td width="50%" align="center"><img width="330" src="docs/screenshots/activities.png" alt="The activities screen: import a FIT, GPX or TCX file, and a strength activity listed below it"></td>
  </tr>
  <tr>
    <td align="center"><b>Warm-ups, animated.</b><br><sub>openGym's exercise set, playing in the workout flow.</sub></td>
    <td align="center"><b>Activities.</b><br><sub>Import from a watch or a phone, then open one to read it back.</sub></td>
  </tr>
</table>

<p align="center">
  <img width="24%" src="docs/screenshots/first-run-location.png" alt="First run: a screen explaining that location is used to draw the route and keep recording with the screen off">
  <img width="24%" src="docs/screenshots/first-run-health-connect.png" alt="First run: a screen explaining that finished workouts and weigh-ins are saved to Health Connect">
  <img width="24%" src="docs/screenshots/first-run-camera.png" alt="First run: a screen explaining that the camera is used only to scan a gym's check-in code">
</p>

<p align="center"><sub>First run asks for one permission at a time, and says what each one is for and what happens without it.</sub></p>

## What works today

| Area | What is there |
| --- | --- |
| **Training** | openGym's own screens: home, plan and routine editing, the workout screen with its rest timer, stats, history, the exercise library and body maps, measurements, settings, modules, backup and import, its translations |
| **Recording a run** | Native GPS with the screen off, turned into GPX 1.1 with heart rate, queued on the phone, uploaded with retry, rebuilt from the spool file if Android kills the process |
| **Activities** | FIT, GPX and TCX import with sets, laps and streams; the activity list and detail with a heart-rate chart; de-duplication on the way in |
| **Gear and goals** | Shoes and bikes with the distance counted against them and wear against what they were bought for; goals for a week, month or year counted from what was recorded |
| **Accounts** | Password sign-in, and real passkeys (WebAuthn): a challenge spent once, the counter checked on every use, and the last passkey refused while there is no password to replace it |
| **Server** | Admin dashboard with users, roles, owner transfer, recovery codes and invites; scoped API tokens; OIDC/SSO; Web Push with keys the server generates; a calendar feed; offline sync |

## How the merge is built

`web/` is openGym's front end, unmodified, talking to `/api`: this backend serves openGym's
own contract as a compatibility layer, keeping each profile's plan and history in the shape
openGym's client already understands. Everything the merge adds lives on `/api/v1`, the
relational API: activities, imports, gear, goals, sync, health. `mobile/` is the Android
shell that loads the same front end. The decisions and their reasons are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); the state of every feature is in
[docs/PARITY.md](docs/PARITY.md).

### Tech stack

| Layer | What it is |
| --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Argon2id |
| Database | PostgreSQL 16 |
| Front end | React 19, Vite, Zustand, React Router 7, Leaflet for the route map |
| Android | Capacitor 8, Gradle, Java plugins, ML Kit barcode scanning |
| Import | fitdecode, gpxpy |
| Coach | openGym's own Node module, pointed at a local Ollama model |
| Run | Docker Compose: `db`, `api`, `coach`, `web` behind nginx |

## Install the Android app

Three builds of the same app, differing only in the exercise media. Each button downloads
straight from the [android-25 release](https://github.com/Lakinstinct/fitness-unified-public/releases/tag/android-25).

[![Download lite](https://img.shields.io/badge/download-lite%20%C2%B7%20248%20MB-2ea44f?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-lite.apk)
[![Download plus](https://img.shields.io/badge/download-plus%20%C2%B7%20450%20MB-1f6feb?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-plus.apk)
[![Download pro](https://img.shields.io/badge/download-pro%20%C2%B7%20785%20MB-8250df?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-pro.apk)

Direct links if a badge does not render: [lite](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-lite.apk) 248,297,485 bytes · [plus](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-plus.apk) 449,674,155 bytes · [pro](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-pro.apk) 784,995,531 bytes.

Version 0.1.25 (versionCode 25), package `app.fitnessunified`, minSdk 24, targetSdk 36. These
are debug builds, signed with this project's own keystore, not a Play Store release: Android
warns about installing from an unknown source and you have to allow it. They will not update
over a release-signed install of the same app. Nothing here has been installed on a phone or an
emulator yet, so the first install is unproven ground.

<details>
<summary>Three media tiers, and which one this is</summary>

CI builds the same app three times. The only difference is the exercise animations, so the
choice is how sharp the motion looks against how big the download is.

| Tier | Exercise animations | Size |
| --- | --- | --- |
| lite | 180 px, the repository's own set (mp4) | 237 MB |
| plus | 240 px animated clips from openGym Plus | 429 MB |
| pro | 360 px animated clips from openGym HD | 749 MB |

The button above is the **pro** tier, the sharpest of the three, and it is the one published
on the [`android-18`](https://github.com/Lakinstinct/fitness-unified-public/releases/tag/android-18)
release. The workflow builds all three; the other two are attached when they are needed.

</details>

## Run it with Docker

```bash
cp .env.example .env          # set POSTGRES_PASSWORD and FU_SECRET_KEY
docker compose up --build
```

- The app: <http://localhost:8090>
- The first account you make is the owner and an admin.
- Four services: `db` (PostgreSQL), `api` (FastAPI), `coach` (openGym's Coach module) and
  `web` (the built front end behind nginx).
- The Coach needs a model to do anything: install [Ollama](https://ollama.com),
  `ollama pull llama3.1`, and point the Coach at it from the admin screen. With no model
  configured its screens say it is off, which is openGym's own behaviour.

### Tests

```bash
cd backend && pytest                 # the backend suite, against a real PostgreSQL
cd web && npx vitest run             # the merge's own unit tests
node web/scripts/passkey-check.mjs   # a real WebAuthn ceremony in Chrome
```

## What does not work yet

The honest list. [docs/PARITY.md](docs/PARITY.md) has the detail, and
[docs/SUBSTITUTIONS.md](docs/SUBSTITUTIONS.md) records what replaces anything a paid
licence, an account or hardware would otherwise block.

- **Nothing phone-side is proven.** The Android app builds in CI, but no run has happened
  on a physical device, and no screen claims otherwise.
- **The merged timeline.** A logged workout and an imported strength activity are still two
  records of the same session rather than one.
- **Sharing and the trainer side** have their consent lifecycle and the trainer's read side
  built and tested; the screens are not there.
- **Garmin Connect** is a command today, not a settings screen, and has not been run against
  a real account. Strava's route is a bulk export through the importer.
- **The Coach** is tested through its proxy and against its own service, but has not been
  driven end to end with a live model.

## Documentation

| Doc | What it answers |
| --- | --- |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Why the backend is Python and the front end is openGym's |
| [PARITY.md](docs/PARITY.md) | Every feature area of both upstreams, and its status |
| [SUBSTITUTIONS.md](docs/SUBSTITUTIONS.md) | What stands in for anything paid, gated or unavailable |
| [API-CONTRACT.md](docs/API-CONTRACT.md) | What `/api` and `/api/v1` answer |
| [SHARING.md](docs/SHARING.md) | The trainer consent model |
| [media/README.md](docs/media/README.md) | The exercise media, and its licences |
| [mobile/](docs/mobile/) | The Android shell, sign-in modes, media tiers, device test plan |
| [CHANGELOG.md](CHANGELOG.md) | What changed, newest first |

---

<div align="center">
<sub>© 2026 Lakshan I R · <a href="https://github.com/lakshanir">lakshanir</a>, co-developer and idea brain</sub>
</div>
