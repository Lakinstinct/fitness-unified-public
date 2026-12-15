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

## The front end is openGym's own, not a likeness of it

The owner's rule is parity with openGym's design, not a design in its spirit, so
the app is openGym's front end rather than a rebuild in its style:

- `web/` is openGym's `frontend/` folder vendored unmodified: its components,
  its `index.css` and tokens, its spacing, radii, motion, navigation and screens.
  Upstream fixes are picked up by copying the folder again, not by re-implementing.
- openGym's frontend imports shared pure modules from its `api/` folder
  (`api/coach/core/*`, `api/library/*`). Those are vendored at the path its
  imports expect. The Node server beside them is not used; the server here is
  `backend/`.
- openGym's client keeps a profile's whole plan and history in one document and
  syncs it with `GET/PUT /api/data` plus a `GET /api/data/rev` poll.
  `app/modules/opengym_compat` stores that document per user in PostgreSQL
  (`opengym_states`) and answers with openGym's own response shapes and cookie
  session, so its screens run unmodified.
- Two namespaces, on purpose: **`/api` is openGym's contract** (what its client
  already speaks) and **`/api/v1` is the merged API** (auth with PKCE for the
  phone, the catalogue, routines, sessions, activity import, sync). Nothing is
  duplicated for show: `/api` exists because the vendored client calls it.
- A screen that exists in openGym is openGym's screen. A screen for a feature
  openGym does not have is assembled from openGym's own components and tokens,
  never from another design language; `docs/PARITY.md` marks which is which.

Where the merged product adds a screen, it adds a file beside openGym's own
(`web/src/views/Activities.jsx`) and touches openGym's source in exactly two
places, both marked with a comment: the router (`App.jsx`) gains two routes, and
the History header gains one button. Everything else in the vendored front end is
untouched, so a later copy of openGym's folder is a small merge, not a rewrite.

What this costs, stated plainly: the profile document and the relational tables
are two representations of related facts, and reconciling them is the next
milestone's real design work. Until then the merged product's training side is
openGym's, running on Postgres, and its activity side is `/api/v1`.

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

## The in-app updater is repointed, not inherited

openGym's phone app can download an APK and hand it to the system installer. Left
alone, that path would install **openGym** over this product, because openGym's
update check asks its own repository for releases. `web/vite.config.js` therefore
pins the update repository to this project's own (`VITE_UPDATE_REPO`, default
`lakshanmodules/fitness-unified`), which has no published releases, so the check
answers "no update" and nothing can be installed. Turning updates on means
publishing this project's own APKs and leaving that pin in place; it must never
be pointed back at openGym.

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

## Licensing

The merged product is **AGPL-3.0-or-later**: openGym and Endurain are both AGPL,
so the merge is too, and neither upstream's name or logo ships here.

- **Source offer.** AGPL §13 asks that anyone who uses the running service over a
  network can get its source. The app's About page now points at this repository
  rather than at openGym's. That offer is only real while the repository is
  public: today it is private, so the offer covers him and nobody else. Making it
  public is his decision, not this agent's.
- **Exercise media.** openGym's stills and animations are Gym visual's and are
  never committed; the phone build fetches the 180 px set at build time under
  openGym's non-commercial-fork allowance. The redistributable set is Everkinetic,
  CC BY-SA 4.0, staged by `scripts/catalogue/stage-open-media.mjs`. Both notices
  are in `NOTICE.md` and on the About page.
- **Substitutions.** Anything blocked on a paid licence, an account or hardware
  gets an open replacement with its licence recorded, and the gap written down:
  `docs/SUBSTITUTIONS.md` is the register, `docs/media/README.md` the long form
  for the picture set.

## The Coach: openGym's own module, run beside the API

The Coach is openGym's largest feature: prompts, a job queue, payload builders,
provider adapters and a validator, 6,345 lines in `api/coach/`. Two options were
on the table, and the decision is recorded here because it shapes the deployment.

**Rejected: reimplement it in Python.** The vendored front end speaks this
protocol exactly (jobs, `cid`-style polling, `disclosure`, `pending/resolve`).
A Python rewrite would be a different coach behind a front end that expects
openGym's, and it would drift every time the upstream moves.

**Chosen: run openGym's module unchanged as its own service.** `coach/` is
`api/coach/` copied verbatim, plus `server.mjs` (ours), which serves its routes on
port 8091 behind a shared secret. The FastAPI backend proxies `/api/coach/*` and
`/api/admin/coach/*` to it, after resolving the session, and tells it who the user
is in `X-FU-User`. The service is never published in compose, so a browser cannot
reach it and cannot forge a user; the secret is the only way in.

Consequences worth knowing:

- `docker compose up` now runs four services: `db`, `api`, `coach`, `web`.
- With `FU_COACH_URL` empty (or the service down) every coach route answers
  openGym's own `503 {code: "off"}`, which is the state its screens were built to
  show. Nothing pretends the feature exists.
- The provider is the admin's choice in the app. The one this project ships
  configured for is a local Ollama model (see `docs/SUBSTITUTIONS.md`): free, no
  account, nothing leaving the machine.
- Updating the Coach means copying `api/coach/` again from the pinned upstream
  commit. `coach/PATCHES.md` says which two files are ours.

## One workout, two records: the merged timeline

This is the first decision in the merge that neither upstream had to make, and it
is recorded here because it will shape the stats screens.

The problem: openGym logs a workout as a session with sets. Endurain imports an
activity as a file with laps, streams and maybe its own sets. On a real day both
describe **one** workout — the session typed into the app and the file the watch
recorded — so a naive merge counts it twice in every total, streak and goal.

The decision: **both records stay, and a link says they are the same workout.**

- `activities.session_id` points at the session it is the same workout as, or is
  null. Nothing is copied between the two, and neither is deleted.
- An activity may only be linked to a session of the same profile that starts
  within two hours of it and is not already claimed by another activity
  (`POST /activities/{id}/link-session`; `409` when it is taken, `404` when the
  session is someone else's).
- `GET /activities/{id}/session-candidates` offers exactly those sessions, so the
  UI never has to guess and the user is never offered a session from a different
  day or a two-a-day's other half.
- The link is undoable, because it is a claim the user makes, not a fact the server
  derived: `{"session_id": null}` clears it.

Rejected alternatives, and why:

- **Merge the two into one row** when a file arrives. It destroys one of them: a
  file has streams and laps the session does not, and a session has RIR, notes and
  a routine day the file does not. Whichever row is kept, something real is lost.
- **Drop the duplicate silently** by time and duration. It is a guess, and a wrong
  guess deletes the user's own record of their training. A link the user confirms
  is the same rule with the guess removed.
- **Count only one side** (activities always win, or sessions always win). That
  hides the other's data: a run has no sets, and a session has no GPS.

**Three ways in, and each one has to work from the phone.** Password (a name or an
e-mail address in the same field, because openGym identifies by name and Endurain by
address), passkey, and the identity provider. The phone cannot use the web session:
the app runs in a WebView at its own origin, so a cookie is invisible to it and a
passkey cannot be minted for the server's relying party. That is why the phone signs
in the way Endurain's app does, with a PKCE exchange for a token
(`web/src/lib/mobile-session.js`), and why the provider flow has a mode of its own:
`mode=app` on `/api/oidc/start` sends the system browser to the provider and comes
back on `opengym://oidc` with a one-time code that is only good with the verifier the
app kept, which `/api/oidc/app/redeem` trades for an API token. Passkeys stay a
browser-only way in until the app can talk to Android's Credential Manager; loosening
the origin check to make them "work" in a WebView would remove the protection that
makes a passkey a passkey.

**Trainer sharing keeps its records in tables, not files.** openGym stores a
member's grants, consents and sharing log as JSON beside the profile document, so a
sync merge cannot touch them. Here they are rows (`share_grants`, `share_consents`,
`share_log`), which gives the same isolation with a foreign key on it: deleting the
member takes their log with them, and nothing else can write to it. The shapes are
upstream's field for field, because its member screens read them as written.

**A consent is never edited in place.** Changing scopes revokes the old consent row
and writes a new one, so "what did he agree to on 4 November" has an answer. The
row carries the version, the hash of the canonical English text and the language it
was read in, and the server refuses a consent whose hash is not the current one
(409 `consent-outdated`, with the current text so the screen can show it again).

**The sharing routes read openGym's cookie and also accept the merged bearer
token.** openGym's own session is a cookie; the phone and the tests carry a bearer
token. Accepting both is a superset of upstream, and it means the same route serves
the SPA and the app without a second surface.

Where the merged totals are today: `GET /api/v1/stats/summary` is the only place
that adds both kinds of training up, and it counts a linked pair once. Time and
distance come from activities, because that is where they are measured; volume and
sets come from sessions, linked or not, because a file rarely carries them; and a
workout is counted as an activity, plus a session only when no activity is linked
to it. Unlinked sessions and unlinked activities are both counted, because nothing
says they are the same workout and guessing by time would delete the user's record
of one of them. openGym's own stats and streaks still read its document, which
holds sessions and no activities, so those numbers are the session side only and
are labelled as such; the merged number is the endpoint's.
