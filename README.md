# Fitness Unified

One self-hosted app for training and activity tracking: the training app of
[openGym](https://github.com/DuarteSantos8/openGym) and the activity tracker of
[Endurain](https://github.com/endurain-project/endurain), merged into one web app
and one Android app.

**How the merge is built.** `web/` is openGym's own React front end, vendored
unmodified, so the training side looks and behaves exactly as openGym does rather
than like a lookalike. It talks to `/api`, which this backend serves as a
compatibility layer, keeping each profile's plan and history in the shape
openGym's client already understands. Everything the merge adds lives on
`/api/v1`, the relational API: activities, imports, gear, goals, sync, health.
`mobile/` is the Android shell that loads the same front end. The decisions and
their reasons are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); the state of
every feature is in [docs/PARITY.md](docs/PARITY.md).

Nothing here is a mock. Every screen reads and writes a real PostgreSQL database
through the real API, every activity shown was parsed from a real file, and every
test runs against a real database rather than a fixture.

## Download the Android app

Three tiers of the same app, differing only in the exercise media they carry.
Each button downloads the APK straight from this repository's
[android-25 release](https://github.com/Lakinstinct/fitness-unified-public/releases/tag/android-25).

| | Download | Size | What is in it |
|---|---|---|---|
| **Lite** | [![Download lite](https://img.shields.io/badge/download-fitness--unified--lite.apk-2ea44f?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-lite.apk) | 248 MB | 180 px exercise media, the repository's own set |
| **Plus** | [![Download plus](https://img.shields.io/badge/download-fitness--unified--plus.apk-1f6feb?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-plus.apk) | 450 MB | 240 px animations from openGym Plus |
| **Pro** | [![Download pro](https://img.shields.io/badge/download-fitness--unified--pro.apk-8250df?style=for-the-badge)](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-pro.apk) | 785 MB | 360 px animations from openGym HD |

Direct links, if a button does not render:
[lite](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-lite.apk) ·
[plus](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-plus.apk) ·
[pro](https://github.com/Lakinstinct/fitness-unified-public/releases/download/android-25/fitness-unified-pro.apk)

**Before you install.** These are debug builds, signed with this project's own
keystore, not a Play Store release. Android will warn about installing from an
unknown source; that warning is expected and you have to allow it. Nothing here
has been installed on a phone or an emulator yet, so the first install is
unproven ground: if it misbehaves, that is a real report and worth filing. The
version is 0.1.25 (versionCode 25) for all three tiers, package
`app.fitnessunified`, minSdk 24, targetSdk 36.

## What runs today

- **openGym's app**, whole: home, plan and routine editing, the workout screen
  with its rest timer, stats, history, the exercise library and body maps,
  measurements, settings, modules, backup and import, its translations.
- **Accounts.** Password sign-in, and real **passkeys** (WebAuthn) with the
  registration and sign-in ceremonies, a challenge spent exactly once, and the
  counter checked on every use. A profile always keeps a way in: the last passkey
  cannot be removed while there is no password.
- **Settings and admin.** Password and e-mail address, scoped API tokens,
  the admin dashboard with users, disable, delete, roles, owner transfer, recovery
  codes, invites with an invite-only switch, and an activity log.
- **Activities.** FIT, GPX and TCX import with sets, laps and streams; the activity
  list and detail with a heart-rate chart; `Idempotency-Key` and content-hash
  de-duplication.
- **Recording a run on the phone.** The native recorder keeps GPS coming with the
  screen off; the app turns its points into GPX 1.1 with heart rate, queues the
  file on the phone, uploads it with retry, and rebuilds a run from the spool file
  if Android killed the process.
- **Gear and goals.** Shoes and bikes with the distance counted against them and
  wear against what they were bought for; goals for a week, month or year counted
  from what was recorded.
- **Media.** openGym's own store for photos, form videos and custom exercise
  pictures, by hash, with a sweep that never runs on a document it cannot read.
- **The Coach**, openGym's own module run as a service, pointed at a local Ollama
  model: free, no account, nothing leaving the machine.
- **Push notifications** over Web Push with VAPID keys this server generates.
- **A calendar feed** (`.ics`) of the plan and, if asked, the finished sessions.
- **The phone's server sign-in**: PKCE, tokens in Android Keystore, no cookie.
- **Sync for an offline client**: `updated_at`, `deleted_at`, `ETag`, `If-Match`
  with `412` on a stale write, and `GET /sync/changes?since=`.

## What does not work yet

The honest list. `docs/PARITY.md` has the detail, and
[docs/SUBSTITUTIONS.md](docs/SUBSTITUTIONS.md) records what replaces anything
that a paid licence, an account or hardware would otherwise block.

- **openGym's social side**: sharing, trainer, community and the inbox.
- **SSO / OIDC**, as a client against a self-hosted provider.
- **Endurain's followers and notifications screens**, and its health metrics
  beyond what Health Connect already gives openGym.
- **The merged timeline**: a logged workout and an imported strength activity are
  still two records of the same session rather than one.
- **Nothing phone-side is proven.** The Android app builds in CI, but no run has
  happened on his device, and no screen claims otherwise.
- The Coach's proxy and service are tested; it has not been exercised end to end
  with a live model yet.

## Android builds

The debug APKs, one per media tier. They are the same app with the same features; only the
exercise animations differ, so the choice is how sharp the motion looks against how big the
download is.

| Tier | Exercise animations | Size | Download |
| --- | --- | --- | --- |
| lite | 180 px, the repository's own set (mp4) | 236.8 MB | [fitness-unified-lite.apk](https://github.com/lakshanmodules/fitness-unified/releases/download/v0.1-r106-android-2.13/fitness-unified-lite.apk) |
| plus | 240 px animated clips from openGym Plus | 428.8 MB | [fitness-unified-plus.apk](https://github.com/lakshanmodules/fitness-unified/releases/download/v0.1-r106-android-2.13/fitness-unified-plus.apk) |
| pro | 360 px animated clips from openGym HD | 748.6 MB | [fitness-unified-pro.apk](https://github.com/lakshanmodules/fitness-unified/releases/download/v0.1-r106-android-2.13/fitness-unified-pro.apk) |

Pro is the sharpest: it carries openGym HD's 360 px animated WebP clips, and at 748.6 MB it is
the heaviest of the three.

**These links need a GitHub account with access to this repository.** The repository is
private, so a download link only works when you are signed in; it returns 404 for anyone else.
Nothing here is public. The release page is
[v0.1-r106-android-2.13](https://github.com/lakshanmodules/fitness-unified/releases/tag/v0.1-r106-android-2.13).

The table is updated in place, under the same tag, when a newer build lands: this release is
the one to look at, not a new one per run.

## Run it with Docker

```bash
cp .env.example .env          # set POSTGRES_PASSWORD and FU_SECRET_KEY
docker compose up --build
```

- The app: <http://localhost:8090>
- The first account you make is the owner and an admin.
- Four services: `db` (PostgreSQL), `api` (FastAPI), `coach` (openGym's Coach
  module, not published) and `web` (the built front end behind nginx).
- The Coach needs a model to do anything: install [Ollama](https://ollama.com),
  `ollama pull llama3.1`, and point the Coach at it from the app's admin screen.
  With no model configured its screens say it is off, which is openGym's own
  behaviour.

### Tests

```bash
cd backend && pip install -e '.[dev]'   # the dev extra carries garmin-fit-sdk, which
                                        # builds the FIT fixture; without it four import
                                        # tests stop at ModuleNotFoundError
cd backend && pytest          # the whole suite, against a real PostgreSQL
cd web && npx vitest run      # the merge's own unit tests
node web/scripts/passkey-check.mjs   # a real WebAuthn ceremony in Chrome
```

## Licence and notices

AGPL-3.0-or-later, because both upstreams are. Neither upstream's name or logo
ships here. openGym's exercise media is Gym visual's and is never committed; the
redistributable picture set is Everkinetic, CC BY-SA 4.0. Every attribution, and
the reason for each, is in [NOTICE.md](NOTICE.md).
