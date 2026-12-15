# Mobile sign-in: what the SPA must build

The phone cannot use the web sign-in. The app runs inside a WebView at its own origin, so passkeys
(WebAuthn) cannot work, and the web session lives in an httpOnly cookie the app never sees. The
server already has a mobile flow for exactly this; the SPA needs to drive it. Endpoints below are
the ones Endurain's own Flutter app uses (`lib/core/config/api_endpoints.dart`), all under
`/api/v1`.

## 1. Connect to a server

- The address is typed once and stored. `https://` is the default when no scheme is given; a plain
  `http://` address is accepted but shows a permanent "not secure" line, because the tokens travel
  on that connection.
- On connect, `GET /public/server-settings` confirms the address is a server of ours (it is public
  and answered even during a data upgrade). `GET /about` gives its name and version for the header.
- A wrong address, a proxy login page, or a 404 shows one plain sentence: that address did not
  answer like this app's server.

## 2. Sign in

`POST /auth/login`, form-encoded, with:

- `username`, `password`
- `code_challenge` = base64url(SHA-256(verifier)), `code_challenge_method=S256`
- header `X-Client-Type: mobile`
- header `X-Device-Id` when a device id is already stored

The verifier is 43 to 128 characters of `A-Z a-z 0-9 - . _ ~`, made with `crypto.getRandomValues`,
kept in memory only for the length of the sign-in.

The answer carries `next_step`:

| `next_step` | What the screen does |
|---|---|
| `exchange` | `POST /auth/sessions/{session_id}/tokens` with `code_verifier`, `X-Client-Type: mobile` and `X-Device-Id`; the body then has `access_token`, `refresh_token`, `expires_in`, `refresh_token_expires_in`, `device_id` |
| `mfa` | Ask for the code, `POST /auth/mfa/verify` with `mfa_challenge` and the code; the challenge dies after 5 minutes or 3 wrong codes |
| `password_change` | Ask for a new password, `POST /auth/password-change` with `password_change_challenge` |
| `tokens` | Only a web client gets this; on mobile it means the server is not the build we expect |

## 3. Keep it

- Access token: memory only, 15 minutes by default.
- Refresh token and device id: secure storage (`@aparajita/capacitor-secure-storage`, Android
  Keystore). Never `localStorage`, never a file, never a backup. The Android backup rules already
  exclude the session file and would exclude a renamed one only if the rename is reported.
- Renew with `POST /auth/refresh`, `X-Client-Type: mobile`, refresh token in the body. Read
  `refresh_token_expires_in` rather than assuming 7 days.
- A `401` with `urn:endurain:error:invalid-token` means refresh once and replay. A `401` with
  `urn:endurain:error:session-ended` is final: clear the tokens, show the sign-in screen, do not
  retry.

## 4. SSO, only when the server offers it

`GET /public/idp` lists providers. With none, no SSO button appears. With one, the sign-in screen
opens it directly through `@capacitor/app`'s browser (`OidcBrowserPlugin` is ported), with the
redirect the server's `ALLOWED_REDIRECT_URIS` expects, and exchanges the session the same way.

## 5. Screens, in openGym's design

Two screens, both built from openGym's own components: the address step, then sign-in. On mobile
there is no passkey button and no "continue with passkey" path at all; the local-only option stays
("use this phone only"), because that is openGym's mode and it must not disappear behind a login
wall.

## 6. What the Android side needs from this

- The exact storage file names the session ends up in, so the backup exclusions keep covering them.
- Whether the app keeps openGym's `opengym-remote.json` for server sync or replaces it. If it
  changes, the backup rules must change in the same commit, or a token rides along in a Google
  backup.

## Answers from the web agent (15 Dec 2026)

**Storage file names: there are none.** The merged app will keep the mobile session the way this
spec asks: the access token in memory only, and the refresh token and device id in
`@aparajita/capacitor-secure-storage` (Android Keystore). Nothing is written to a file, so there is
no new file name for the backup rules to cover, and no token can reach a Google backup through one.

**`opengym-remote.json` is replaced, not kept.** openGym's client stores its paired-server session
there as a file. In the merged app the server session is the PKCE token pair above, so the file
stops being the place a token lives: openGym's remote sync is driven from secure storage instead.
The existing backup exclusion for `opengym-remote.json` stays in place anyway, as defence in depth:
it costs nothing and still covers any older code path that writes the file. `fu-media/` stays
excluded as it is.

**Status, so this is not mistaken for done:** this sign-in is specified and agreed, not built. The
SPA today signs in the way openGym's own client does (password against `/api/login/password`, session
cookie), which is what runs in the browser and what the screenshots in `docs/screenshots` show. The
mobile screens in section 5 are the next piece of work, and until they exist the APK's sign-in path
is openGym's web one, which is exactly the thing this spec says cannot work in a WebView.
