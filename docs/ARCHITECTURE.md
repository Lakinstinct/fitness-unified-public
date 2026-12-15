# Architecture decision: one stack for a merged openGym and Endurain

Written after reading both codebases at the commits recorded at the bottom.
This is the decision the rest of the repository follows, with the reasoning, so
a later change has something to argue against.

## The two upstreams, as they actually are

| | openGym | Endurain |
| --- | --- | --- |
| Backend | Node, plain `node:http`, ~27k lines across `api/` (coach, trainers, integrations, library, oidc) | Python FastAPI, 1,750 files, ~312k lines, SQLAlchemy + Alembic |
| Storage | JSON files (`db.json`, `state-<user>.json`) in a `data/` folder, atomic writes | PostgreSQL, 31 migrations |
| Frontend | React 19 + Vite + Zustand, 1,688 source files, ~441k lines, Capacitor for iOS and Android | Vue 3 + TypeScript + Tailwind + Pinia + TanStack Query, 666 files, ~134k lines |
| Domain weight | Training: routines, guided sessions, plate math, progression rules, 5,632-exercise catalogue, watch and widget apps | Activity tracking: activities, laps, sets, streams, gear, health, sleep, goals, followers, visibility, Strava and Garmin sync |
| Import | none | FIT, GPX, TCX parsers (`fitdecode`, `gpxpy`, `tcxreader`), plus Strava and Garmin Connect |
| Auth | passkeys, pairing code for the phone, scoped `ogt_` API tokens, OIDC | username/password, PKCE for mobile, JWT with rotation and reuse detection, MFA, SSO, API keys with scopes |

Two different stacks cannot both survive a merge. The question is which layer
each one keeps.

## Decision

**One backend: Python FastAPI on PostgreSQL (Endurain's).**
**One frontend: React + Vite (openGym's), which is also the Android app.**

### Why the backend is Python

- openGym's persistence is JSON files written atomically. A merged product needs
  relational data: sets that belong to a session that belongs to a user, with
  indexes, constraints and migrations. The JSON store is replaced no matter
  which language wins, so its language is not the deciding factor.
- Endurain's domain is already a database: 18 tables in this repository's first
  migration, 31 in Endurain itself, with the activity, lap, set and stream model
  that the training side also needs.
- The hard, valuable, easy-to-get-wrong part of the merged backend is file
  import. Endurain's FIT parser is mature and the libraries it uses
  (`fitdecode`, `gpxpy`) are Python. Rewriting that in Node would be the single
  largest, least rewarding port in the project.
- Porting openGym's Node API to FastAPI is bounded work: its handlers are
  business logic over a JSON store, roughly 27k lines including tests, and the
  data layer under them is being replaced anyway.

### Why the frontend is React

- openGym's Capacitor project **is** the Android shell. Its native glue (secure
  storage, local notifications, barcode scanning, filesystem, splash, keep-awake)
  is written against its React bundle. Keeping React keeps that shell and that
  glue as they are, which is what makes the Android app nearly free.
- The alternative is worse by a wide margin: porting 441k lines of training UI
  into Vue **and** re-porting all of that mobile glue, while the reward is only
  avoiding a port of Endurain's 134k lines of Vue.
- React is also where openGym's design system lives (`frontend/src/index.css`:
  the black page, the near-neutral surface ramp, one accent, hairlines, a rem
  type scale). The user's instruction is that the merged product looks like
  openGym, so keeping its sheet is keeping the look.

**What the other side costs, stated plainly:** Endurain's Vue screens (activity
analytics, gear, health, goals, social) have to be rebuilt in React. That is the
price of the decision, and it is the smaller of the two prices.

## The stack, end to end

| Layer | Choice | Why, and what it replaces |
| --- | --- | --- |
| Web app | React 19 + Vite + TypeScript, hash routing, `base: "./"` | openGym's own stack. Hash routing and a relative base mean the same `dist/` works behind nginx and inside the Capacitor WebView with no server rewrite. |
| Android | Capacitor shell loading the same `dist/` | openGym's shell. The SPA resolves its API base at runtime, so the phone points at whichever server the user paired with. |
| API | FastAPI, one app under `/api/v1` | Endurain's API surface and error shapes. openGym's `/api/*` handlers become `/api/v1/*` resources. |
| Database | PostgreSQL 16 | Endurain's. Replaces openGym's JSON files. |
| Migrations | Alembic, one revision per schema change | Endurain's. openGym had none, because files needed none. |
| Auth (web) | Access token in memory, refresh token in an httpOnly `SameSite=Strict` cookie, `Origin` checked on the two cookie routes | Endurain's documented contract, kept because the phone and the browser already rely on it. |
| Auth (mobile) | `X-Client-Type: mobile`, PKCE `S256`, session then tokens in the body, `X-Device-Id` | Endurain's, kept exactly so an existing client keeps working. |
| Auth (machines) | Scoped API keys (`fu_…`) | openGym's `ogt_` tokens and Endurain's API keys, one mechanism. |
| Background jobs | FastAPI background tasks, with a durable `import_jobs` row as the state | openGym had an in-process queue; Endurain has APScheduler and durable jobs. This is the smallest honest version: the job row survives a restart and a retry is a no-op, but there is no worker process yet. |
| File handling | Upload written to `data/imports/<user>/`, hashed for identity, parsed by format, then rows | Endurain's pipeline. The hash makes a repeat import a no-op; the `Idempotency-Key` makes a retried request return the first job. |
| Import parsers | `fitdecode`, `gpxpy`, and a namespace-tolerant TCX reader on the standard library | Endurain's FIT field mapping, reproduced: `set` gives duration, repetitions, weight, set_type, start_time and the raw category pair; `exercise_title` gives the names. |
| Sync | `updated_at`/`deleted_at` on every syncable row, `ETag`/`If-Match` on writes, `GET /sync/changes?since=` | New. openGym's phone is offline-first and Endurain's is server-authoritative; the merged app has to be both, so a phone can push what it logged in a basement. |

## What was designed new, because neither upstream had it

- **The merge itself.** openGym has routines and sessions; Endurain has
  activities. A workout logged in the app and a strength activity imported from
  a watch are the same thing to a user, so both exist and both carry sets. This
  round stores them separately (workout sets on a session, imported sets on an
  activity) and does not yet reconcile them into one timeline; that is a
  decision for the next milestone, not something to fake now.
- **The delta sync surface** (section above). Neither upstream exposes it in
  this shape.
- **The screens that are new** were built in openGym's language rather than
  imported from Endurain's: the activity list and the activity detail page
  (metrics, sets table, laps) follow openGym's card, hairline and type rules.
  Where openGym has no equivalent, the layout is a straightforward list of
  labelled rows, which is how openGym presents summary data.

## The API namespace and the pairing question

- The namespace is `/api/v1`, Endurain's. openGym's paths are mapped onto it
  rather than kept alongside, so there is one contract and one OpenAPI document.
- openGym's pairing endpoints are **kept** as a secondary link path: the merged
  backend accepts a pairing code and exchanges it for a mobile session, so the
  phone can be connected either by pairing or by PKCE sign-in. The PKCE route is
  the primary one because it is the one Endurain's contract defines.

## Upstream commits read for this decision

- openGym `1160bc003c7f568482331a089dcba18e6a472036` (2026-12-13)
- endurain `8ababe35321e32f7f9c8d847aec4880db61eec82` (2026-12-07)
