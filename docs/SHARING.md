# Sharing with a trainer

openGym's member-facing sharing is the only part of it that carries personal data
to another account, so it is built in phases and `/api/config` advertises
`trainers` only when the phase that makes the flow usable end to end is in.

Reference: `src-upstream/openGym/docs/TRAINERS.md` (roles, the four categories,
the four levels, connecting, the gym lead row, changing and ending), and the
client contract in `web/src/lib/sharing-api.js` and
`web/src/lib/sharing-scopes.js` (`CATEGORIES`, `LEVELS`, `rank`).

## Rules the implementation has to keep

- A code is single use, short lived, and stored only as a hash. Nothing about a
  member is visible before the trainer's request is accepted.
- A grant names categories and a level per category. The member's answer is what
  turns a request into a grant; silence is never consent.
- The member's consent is recorded with the wording's version and a hash of the
  text they agreed to, so a later change of wording is visible rather than
  retroactive.
- Every read by a trainer, every change of scope and every end of a grant is
  written to the member's sharing log. The member can see the log and can export
  it.
- Ending a grant takes effect on the next read. It does not depend on the trainer
  doing anything.
- A member's own view of their data is never affected by a grant: the trainer
  gets a separate, read-only surface with the granted categories and nothing else.

## Phases

| Phase | What it adds | State |
| --- | --- | --- |
| 1 | Data model and lifecycle: codes (hash only), requests, grants with per-category scopes, consent record, sharing log, and the member endpoints (`/api/sharing`, `/code`, `/connect`, `/decline`, `/update`, `/disconnect`, `/log`, `/export`) | done for a trainer without a gym. Tables `share_codes`, `share_grants`, `share_consents`, `share_log` (migration `e629bfa23c44`), and 15 tests in `tests/test_sharing.py` cover the whole lifecycle. The trainer's own side (`/api/trainer`, codes, answering a request, disconnecting) came with it, because a grant nobody can answer would leave every connection pending |
| 2 | The trainer's side: the granted read surface, and the dashboard that reads a member's granted categories | read side done: `GET /api/trainer/members` and `GET /api/trainer/member` project the member's own profile document through their grant, category by category, and every look is written to the member's log. 9 tests, and 4 more checking the projection against upstream's own `projections.js`. The photo endpoint is in too (`GET /api/trainer/member/photo`): one progress photo by its sha256, with the grant read again for that one file, a paused grant refused, a hash that is not one of that member's progress photos refused, and the look written to their log (7 tests). The write core is ported and tested (`sharing/ops.py`, from upstream's `api/trainers/ops.js`): the whitelist of patch operations a trainer may send, applied to the member's own document with the client's own stamps (`opengym_compat/stamps.py`) so their devices merge the change instead of reverting it, an inverse for every operation, the member's undo (`apply_restores`), and the fingerprint that lets an undo say "you changed it since" (15 tests). The change route is in (`POST /api/trainer/ops`, applying only where the member granted "Change directly"), and so are the member's side of it: `GET /api/sharing/changes` lists what trainers changed and what can still be undone, and `POST /api/sharing/undo` puts an entry back as the member's own newest edit, asking first (409 `changed-since`) when they changed the same entry since. Each change is a row (`share_changes`, migration `b7f1c2d3e4a5`) holding its inverse and the fingerprint of what it left behind (9 route tests, 15 on the operations themselves). The inbox is in: `GET /api/sharing/inbox`, `/seen` and `/answer` over a `share_inbox` table (migration `c8e2d3f4a5b6`). A write at the "Suggest" level is now a suggestion rather than a refusal: its operations are checked on a copy when the trainer proposes them and stored, the member sees what it would do, and accepting it applies exactly those operations with `accepted` set, undoable like any other change. A suggestion whose connection ended, or whose category the member has since turned off, expires instead of applying. `POST /api/trainer/comment` puts a trainer's note on one of the member's workouts in that inbox, on the workouts category at view or above (there is no "comment" level; commenting is the smallest thing a shared category allows). `POST /api/trainer/assign` copies one of the trainer's own routines into one to fifty members at once: the routine and the custom exercises it needs travel without their media, the copy carries an origin naming the trainer, their routine and this server (migration-free, `opengym_compat/origin.py`), and each member is applied, proposed or skipped on their own grant, with a name only for someone this trainer may see. 21 route tests. Not started: notices and offers, and the two screens |
| 3 | The trainer's own screens in the SPA, built from openGym's `Settings` rows and `Segmented`, and `trainers: { on: true }` in `/api/config` | done for a trainer without a gym: both screens are openGym's own (`views/MyTrainer.jsx` at `/settings/trainer`, `views/Trainer.jsx` at `/trainer` and `/trainer/m/:id`), wired to the routes above, with the member's preview (`GET /api/sharing/preview?grant=`) so "see what Marco sees" answers with the trainer's own projection, every shared category clamped to view. `/api/config` carries `trainers: { on, leadAccess: "row", roles: { trainer, lead } }` to a signed-in account when `FU_TRAINERS` is on, which is the default; `roles.trainer` turns true the first time a member connects, so the dashboard appears then and never before. 5 web tests, 4 on the flag. Not started: gym surfaces, which read `/api/gym*` (phase 4) |
| 4 | Gyms: a gym entity, a lead row, joining and leaving, and the gym's view of its members | not started |

## The vocabulary is already ported, and checked against upstream

`backend/app/modules/sharing/scopes.py` and `consent.py` are ports of
`api/trainers/scopes.js` and `api/consent.js`. They are not trusted because they
look the same: `backend/tests/fixtures/sharing-parity.json` is generated from the
upstream modules themselves, 72 lead-row cases and every clean-scope case included,
and `backend/tests/test_sharing_scopes.py` compares the port against it. Regenerate
with:

    node scripts/sharing/parity-fixture.mjs ../src-upstream/openGym > backend/tests/fixtures/sharing-parity.json

That check found a real difference on the first run: JavaScript treats an empty
scope map as truthy and Python as falsy, so the port was falling back to the
consent screen's defaults where upstream clamps everything to off. The port now
uses `None` for "no scopes yet" and an empty map for "nothing shared", which is what
upstream does.

Phase 1 and 2 are backend-only and are proven by tests, not by a browser. Phase 3
is the first point at which anything is visible to a member, and it is the first
point at which the flag may be advertised.

## What phase 1 does, and where it stops

Implemented, tested, and reachable only with `trainers` off (so no screen calls it yet):

| Route | What it does |
| --- | --- |
| `POST /api/trainer/codes` | a trainer makes a code; shown once, stored as a hash, 7 days, one use unless asked otherwise |
| `POST /api/trainer/codes/revoke` | a trainer kills a code they made |
| `POST /api/sharing/code` | a member checks a code: who the trainer is, the defaults, the consent text |
| `POST /api/sharing/connect` | the member's yes: a pending grant with per-category scopes and a consent row |
| `POST /api/sharing/decline` | "not now": nothing is created, the code stays usable, the member's log says no |
| `POST /api/trainer/requests/answer` | the trainer accepts or turns down a pending request |
| `GET /api/sharing` | the member's connections, their scopes, whether each is paused, and why |
| `POST /api/sharing/update` | the member changes scopes; a new consent row is written and the old one revoked |
| `POST /api/sharing/disconnect` | the member ends it; the trainer loses the member on their next read |
| `POST /api/trainer/disconnect` | the trainer ends it |
| `GET /api/sharing/log` | the member's log, newest first, paged by `before` |
| `GET /api/sharing/export` | everything kept about this member's sharing, in one file |
| `POST /api/admin/users/trainer` | an admin or the owner makes someone a trainer, or stops them |

Two limits, stated rather than hidden:

- **No account budgets.** Upstream spends a budget on every one of these routes
  (`api/budgets.js`). This build has no budgets module, so a wrong code is counted
  per address and per account in memory and paused after eight tries in ten
  minutes. That stops a guesser; it does not survive a restart and it does not
  throttle a member who is merely busy. When budgets land, these routes use them.
- **Pausing is checked, not pushed.** A connection is live while the trainer may
  still train (`users.is_trainer`), and `GET /api/sharing` says `paused:
  "not-trainer"` when they may not. Nothing is deleted when the role goes, because
  the member's log has to keep saying what happened.

Gyms are phase 4. The columns (`gym_id`) and the response keys (`gym`, `gyms`,
`leadOnly`, `leadMode`) exist and are null or empty, so the member screen's shape
does not change when gyms arrive.

## The trainer's read, and the two numbers that are not upstream's

`GET /api/trainer/members` and `GET /api/trainer/member` are a port of
`api/trainers/projections.js` over the member's own profile document, so a number a
trainer sees is the number the member sees on their own screen. A category at `off`
is not in the answer at all - not empty, absent - and no route takes a category as a
parameter, so there is nothing to ask for directly. Every read writes to the
member's log, folded into one line per day, person and category, so a dashboard that
refreshes does not fill the log with the same sentence.

The port is checked against upstream rather than against itself:
`backend/tests/fixtures/projection-parity.json` is generated from openGym's own
`projections.js` over one document and six sets of levels, and
`tests/test_sharing_projections.py` compares every category, key for key. Regenerate
with:

    node scripts/sharing/projection-parity.mjs ../src-upstream/openGym > backend/tests/fixtures/projection-parity.json

That check found two shapes I had wrong - the week is `{done, planned}` rather than a
count, and the weight trend is `{last, d, delta, days}` - which is exactly the kind of
difference that would have broken a screen without breaking a test.

Two numbers are still this build's own, and they are named rather than hidden:

- **streak.** openGym's is the freeze-rule walk in `api/coach/core/streak.js`, which
  the member's own phone runs. This build counts weeks in a row with a session. It
  will agree most of the time and disagree when the freeze rule is doing its job.
- **planned days this week.** upstream asks its planner (`api/queue.js`: the queue,
  pins and the combined pick). This build counts days the plan names something for
  that is not a rest day, so it can overcount a day whose routine was deleted.

Both are behind the same `levels` checks as everything else, so neither can show
anything that was not granted. Porting `queue.js` and `streak.js` is the work that
closes the gap, and until then a trainer sees a number that is close rather than
identical, and the member's own screens are unaffected either way.

## What is deliberately not copied

openGym's trainer role is granted by an administrator. This build keeps that:
`users.is_owner` already exists for the account-level admin, and a `is_trainer`
column is added in phase 2 rather than letting any account mint codes.
