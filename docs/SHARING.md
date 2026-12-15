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
| 1 | Data model and lifecycle: codes (hash only), requests, grants with per-category scopes, consent record, sharing log, and the member endpoints (`/api/sharing`, `/code`, `/connect`, `/decline`, `/update`, `/disconnect`, `/log`, `/export`) | not started |
| 2 | The trainer's side: their code screen, their request inbox, the answer endpoint, and the granted read surface | not started |
| 3 | The trainer's own screens in the SPA, built from openGym's `Settings` rows and `Segmented`, and `trainers: { on: true }` in `/api/config` | not started |
| 4 | Gyms: a gym entity, a lead row, joining and leaving, and the gym's view of its members | not started |

Phase 1 and 2 are backend-only and are proven by tests, not by a browser. Phase 3
is the first point at which anything is visible to a member, and it is the first
point at which the flag may be advertised.

## What is deliberately not copied

openGym's trainer role is granted by an administrator. This build keeps that:
`users.is_owner` already exists for the account-level admin, and a `is_trainer`
column is added in phase 2 rather than letting any account mint codes.
