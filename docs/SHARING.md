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
| 2 | The trainer's side: the granted read surface, and the dashboard that reads a member's granted categories | the endpoints are in (`GET /api/trainer`, codes, answer, disconnect); the projection of a member's data to a trainer is not started |
| 3 | The trainer's own screens in the SPA, built from openGym's `Settings` rows and `Segmented`, and `trainers: { on: true }` in `/api/config` | not started |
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

## What is deliberately not copied

openGym's trainer role is granted by an administrator. This build keeps that:
`users.is_owner` already exists for the account-level admin, and a `is_trainer`
column is added in phase 2 rather than letting any account mint codes.
