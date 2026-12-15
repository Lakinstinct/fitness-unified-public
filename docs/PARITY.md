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
| Passkeys (WebAuthn) | not started | Needs the `webauthn` package; the sign-in screen's passkey button is dead until then. Substitute decided: implement it natively, not a replacement service |
| Coach (LLM chat, plans, reviews) | partial | openGym's own coach module runs unchanged as `coach/` (21 routes) behind a secret, proxied by the backend after it resolves the session; the provider is a local Ollama model. Tested through the proxy and against the real service; not yet exercised with a live model |
| Push notifications | done | Web Push with VAPID keys this server generates and keeps (`/api/push/public-key`, `subscribe`, `unsubscribe`, `test`). A dead subscription (404/410) is removed rather than retried, and an endpoint cannot be re-filed under another profile. 6 tests |
| OIDC / SSO | done | A client for any standard provider: discovery, authorization code with PKCE and nonce, id_token verified against the provider's own JWKS, link by subject then by verified e-mail, first account owns the instance. `/api/oidc/start`, `/api/oidc/callback`, link/unlink from Settings (refused when the provider is the only way in), and the admin panel's state and check. `/api/config` advertises it so openGym's SSO button appears. 5 tests against a stub provider that really signs its tokens |
| The phone's provider sign-in | done | `mode=app` on `/api/oidc/start` (a fixed return list, a PKCE challenge the app keeps, and a one-time code), the callback coming back on `opengym://oidc`, and `POST /api/oidc/app/redeem` trading code + verifier for an API token. 4 tests against the stub provider |