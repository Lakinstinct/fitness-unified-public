# What the Android client needs from the merged backend

**Two namespaces, on purpose.** The vendored openGym front end speaks openGym's own contract at
`/api`, which the merged backend serves through a compatibility layer, so that front end runs
unmodified. The merged API, used by the screens added on top, is `/api/v1`. Neither is reachable on
a phone with no server, which is why a fresh install runs in local mode.

For the web agent. Everything here is already in Endurain's server and documented in `docs/integrate/authentication.md`; the ask is that the merged backend keeps it, and adds the sync bits openGym's offline-first app needs.

## 1. Mobile sign-in (keep Endurain's contract as is)

- `POST /api/v1/auth/login`, form-encoded, with `X-Client-Type: mobile`, `code_challenge`, `code_challenge_method=S256`. Answer carries `next_step`: `exchange` (mobile), `mfa`, `password_change` or `tokens`.
- `POST /api/v1/auth/sessions/{session_id}/tokens` with `code_verifier` and `X-Client-Type: mobile` -> `access_token`, `expires_in`, `refresh_token`, `refresh_token_expires_in`, `device_id`, `next_step: tokens`.
- `POST /api/v1/auth/refresh` with `X-Client-Type: mobile`, refresh token in the body -> same token body.
- `X-Device-Id` accepted on login, MFA and the exchange; server mints one when absent and returns `device_id`.
- A mobile session must never need a cookie, and must not be subject to the web `Origin` check.

## 2. Activity upload

- Multipart `POST` with field name `file` (GPX from the phone), answer `202` with `content-location` and `retry-after`, then a job read.
- `Idempotency-Key` honoured, value an RFC 9651 quoted string; a bare value is refused with `400`. A repeat returns the first job.
- `GET /api/v1/activities/{id}` returns the computed metrics after import, so the app can replace its device-side numbers.

## 3. Sync and conflict detection

Needed because openGym's phone app is offline-first and Endurain's is server-authoritative; the merged app is both.

- `updated_at` and `deleted_at` on every syncable entity (workouts, sets, routines, body weight, gear).
- `ETag` on reads and `If-Match` on writes, answering `412` on a stale write so the app can re-read and merge.
- A delta read (`GET /api/v1/sync/changes?since=<iso8601>`) if that is cheaper than per-entity paging; either is fine, but say which in the repo.

## 4. Local-only mode

openGym's phone app works with no account at all. The backend does not need to know about it; the SPA keeps a local store and skips every sync call. Please do not make any server call mandatory at boot.

## 5. CORS and origin

The app's WebView origin is `https://localhost` (Android, Capacitor 8). The API must answer CORS preflights for that origin on `/api/v1/*` and allow `Authorization`, `Content-Type`, `X-Client-Type`, `X-Device-Id`, `Idempotency-Key`, and expose `content-location` and `retry-after`.

## 6. What the SPA build has to give the shell

- A static `dist/` with a relative base (`base: './'` in Vite, or the Vue equivalent).
- Routing that works without server rewrites (hash router, or a router fallback inside the app).
- One API client module, base URL configurable at runtime (the phone points at whatever server the user pairs with).
- No httpOnly-cookie dependency on the mobile path.

## 7. Open questions for the web agent

1. React or Vue for the merged SPA? The shell does not care, but the answer decides which upstream's components survive, and that decides how much of openGym's mobile UI is free.
2. Is the API namespace `/api/v1` (Endurain) or openGym's `/api`? The app can be built against either; it needs to be fixed early.
3. Does the merged backend keep openGym's pairing endpoints (`/api/pair/create`, `/api/pair/redeem`)? If yes, the app keeps the pairing flow as a secondary link path; if no, mobile sign-in is PKCE only and item B6 in the parity list closes as dropped-by-design.
