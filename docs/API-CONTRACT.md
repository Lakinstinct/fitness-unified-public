# API contract: what the Android shell can rely on

Answers to the contract questions raised by the Android agent, plus the parts
that are already true in `backend/`.

## 1. Namespace

**`/api/v1`.** Endurain's namespace wins; openGym's `/api/*` handlers are mapped
onto it. There is one OpenAPI document at `/api/v1/openapi.json` and one docs
page at `/api/v1/docs`.

## 2. Mobile sign-in (Endurain's contract, kept)

```
POST /api/v1/auth/login            form-encoded
  X-Client-Type: mobile
  X-Device-Id: <optional, 43 chars of A-Za-z0-9-_>
  username, password, code_challenge, code_challenge_method=S256
-> 200 {"next_step":"exchange","session_id":"…","device_id":"…"}

POST /api/v1/auth/sessions/{session_id}/tokens
  X-Client-Type: mobile
  {"code_verifier":"…"}
-> 200 {"next_step":"tokens","session_id","access_token","expires_in",
        "refresh_token","refresh_token_expires_in","token_type":"bearer","device_id"}

POST /api/v1/auth/refresh
  X-Client-Type: mobile
  {"refresh_token":"…"}
-> 200 same token body
```

- A mobile session never needs a cookie, and the `Origin` check applies only to
  `X-Client-Type: web`.
- Refresh tokens rotate. Presenting a rotated token ends the session, so the app
  must replace its stored refresh token on every refresh, and on a `401` with
  `urn:fu:error:session-ended` it must sign in again rather than retry.
- `next_step` is always present. `mfa` and `password_change` are not implemented
  yet; a client should treat an unknown value as a hard stop, not a loop.

## 3. Activity upload

```
POST /api/v1/activities/import      multipart/form-data, field name "file"
  Idempotency-Key: "any-quoted-string"
-> 202
   content-location: /api/v1/activities/import/{job_id}
   retry-after: 2

GET /api/v1/activities/import/{job_id}
-> {"job_id","status":"queued|running|done|failed","activity_id","error","detail"}
```

- The `Idempotency-Key` value **must** be an RFC 9651 quoted string
  (`"abc"`). A bare value is `400`, matching Endurain.
- A repeated key returns the first job, with the same `content-location`.
- The same file uploaded under a different key is deduplicated by content hash
  and answers with a job already in `done` state.
- `.fit`, `.gpx` and `.tcx` are accepted. Anything else is `415`.
- `GET /api/v1/activities/{id}` returns the computed metrics after import, so the
  app can replace its device-side numbers.

## 4. Sync and conflict detection

- Every syncable entity has `updated_at` and `deleted_at`: workout sessions,
  workout sets, routines, routine days, routine exercises, activities.
- Reads of a session and an activity carry `ETag`. Writes
  (`PATCH /training/sessions/{id}`, `PATCH /training/sets/{id}`,
  `PATCH /activities/{id}`) accept `If-Match` and answer **`412`** with the
  current `ETag` when the row moved on.
- Delta read:

```
GET /api/v1/sync/changes?since=<iso8601>&limit=500
-> {"since","next_since","count","items":[
     {"entity":"workout_set","id":"…","updated_at":"…","deleted_at":null}
   ]}
```

`next_since` is the server's clock at the start of the request; send it back as
`since` next time. A deletion appears as an item with `deleted_at` set.

## 5. Local-only mode

Nothing in the SPA calls the server at boot unless it has to. The sign-in screen
is the first network call; with no server configured, the app stays on it. The
API base is resolved at runtime, in this order: `localStorage["fu_api_base"]`,
`window.__FU_API_BASE__`, then the page's own origin.

## 6. CORS and origin

Allowed origins are configured (`FU_ALLOWED_ORIGINS`) and include
`https://localhost` and `capacitor://localhost` for the shell. Preflights are
answered for `/api/v1/*` with `Authorization`, `Content-Type`,
`X-Client-Type`, `X-Device-Id`, `Idempotency-Key` and `If-Match`, and
`content-location`, `retry-after` and `ETag` are exposed.

## 7. What the SPA build gives the shell

- `web/dist/` is a static bundle with `base: "./"`, so it loads from any path.
- Routing is hash-based (`#/today`, `#/activities`, `#/activity/{id}`,
  `#/settings`), so no server rewrite is needed.
- One API client module (`web/src/lib/api.ts`) with a runtime-configurable base.
- No httpOnly-cookie dependency on the mobile path: the client sends
  `X-Client-Type: mobile` when it detects Capacitor and then uses the body
  tokens. The browser path keeps the cookie.

## 8. Pairing

openGym's pairing is **kept** as a secondary link path, in addition to PKCE:

```
POST /api/v1/auth/pair/create    (signed in)  -> {"code","expires_at"}
POST /api/v1/auth/pair/redeem    (phone)      -> session + tokens
```

This endpoint is specified but not built in this milestone. Until it is, PKCE is
the only sign-in path for the phone. It is listed here so the shell can leave a
slot for it rather than treat it as dropped.

<!-- BEGIN GENERATED: permissions (mobile/permissions/disclosure.py) -->

## Permissions

`GET /api/v1/permissions` returns the app's permission disclosure, generated from the built Android manifest. No authentication: it describes the app, not the account.

42 permissions, 41 of them ones Android can ask a person about. Each entry carries `why` (plain English), `need` (`required` or `optional`), `if_refused`, `feature`, `group`, `prompts` (whether Android ever shows a dialog) and `audience` (`you`, or `internal` for a permission the app defines for itself). Which library declared a permission is in `mobile/permissions/merged-manifest.json`, not here: the payload says the same thing whether it was built from that snapshot or from Gradle's merged manifest, so the two can be compared byte for byte.

```
GET /api/v1/permissions
-> 200 {
     "counts": {"total": 42, "asked": 41, "required": 9, "optional": 32},
     "groups": [{"id": "location", "title": "Location", "items": [
        {"id": "android.permission.ACCESS_FINE_LOCATION", "short": "Precise location",
         "why": "…", "need": "optional", "if_refused": "…", "feature": "…",
         "prompts": true, "audience": "you"}]}],
     "first_start": [{"id": "location", "permissions": ["…"], "title": "…"}],
     "permissions": [ … every permission, flat … ]
   }
```

`first_start` is the order the phone asks in: one screen per ask on first start, each with the permissions it covers. The app renders those screens from this file, so a new ask cannot ship without a reason written for it.

<!-- END GENERATED: permissions -->
