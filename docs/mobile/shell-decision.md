# Android app: shell decision

**Status:** proposed, not yet pushed. `lakshanmodules/fitness-unified` did not exist when this was written (checked 15 Dec 2026, 23:30 and 23:40 IST), so no code is in the repo yet.
**Owner:** Android agent. Repository and web app: web agent.

## The decision

One Android app, built as a **Capacitor 8 shell taken from openGym's `frontend/android` project**, wrapping the **merged single-page app** that the web agent builds. Every native capability the merged app needs is a Capacitor plugin inside that project. Sign-in against the merged backend uses **Endurain's mobile PKCE contract**.

Three stacks are in play upstream. openGym's UI is React 19 + Vite + zustand, shipped to phones inside a Capacitor WebView. Endurain's web UI is Vue 3 + Pinia + TanStack Query. Endurain's phone app is a separate Flutter app (endurain-flutter v0.13.0). One APK cannot carry two UI codebases, so the shell question is really "which UI ships on the phone". It has to be the merged web app, because that is the only place where openGym parity and Endurain parity can each be finished once.

## Why Capacitor, from the code

1. openGym's mobile app already *is* its web app in a WebView: `frontend/package.json` has `build:mobile` = `VITE_MOBILE=1 vite build && … && cap sync`. openGym mobile parity comes almost free if the merged SPA keeps the openGym screens.
2. openGym's native layer is already written: 83 Java files under `frontend/android/app/src`, about 20 hand-written plugins (Health Connect read/write, rest-timer foreground service with tones and speech, scheduled gym reminders and nudges, home-screen widgets, Wear OS bridge, Garmin Connect IQ link, NFC tags, barcode scanning, Android Keystore secure storage, local notifications, PDF print, self-update, backup-folder picker, OIDC browser, icon/accent/text-scale theming). A Flutter or Kotlin shell throws all of that away and rebuilds it.
3. Endurain's mobile needs are mostly HTTP plus platform health: PKCE login, activity upload with `Idempotency-Key`, read-back of server metrics. Health Connect is the one heavy piece, and `HealthConnectPlugin` already reads and writes it.
4. The phone build stays in the same repo as the web build, so a UI change is one commit rather than two.

## What it costs, honestly

Endurain's Flutter app has native things a WebView does not. Those become new Capacitor plugins, and none are started:

| Endurain mobile capability | Under this shell |
|---|---|
| BLE heart-rate / power / cadence sensors during a recording | New Capacitor BLE plugin (Android GATT). Not started. |
| Background GPS recording, foreground service, auto-pause, countdown | New plugin + service; openGym's `RestTimerService` is the pattern to copy. Not started. |
| GPX 1.1 generation, local SQLite store, upload queue with backoff | Doable in the SPA: SQLite via a Capacitor SQL plugin, GPX in JS. Not started. |
| Health Connect write of workouts with route | `HealthConnectPlugin` writes workouts already; route write needs adding. Partial. |
| Wear OS workouts reaching the phone | openGym has the Wear bridge; the Endurain watch piece needs mapping. Not started. |

## Alternatives rejected

- **Flutter shell (endurain-flutter as the base).** The merged UI would have to be rebuilt in Dart, or the merged SPA embedded in a WebView inside Flutter. Either way openGym's plugin layer is rebuilt and the UI splits into two codebases permanently: every openGym screen would need a Dart twin.
- **Native Kotlin + Compose.** Same double-build problem, with no upstream to copy from.

## Authentication against the merged backend

The SPA runs at the WebView's own origin, so passkeys cannot work there and httpOnly cookies are awkward. That is exactly why openGym built a pairing code and why Endurain built a separate mobile flow. The merged app uses Endurain's contract, which is already server-side:

1. `POST /auth/login` with `X-Client-Type: mobile`, `code_challenge`, `code_challenge_method=S256` -> `next_step: exchange`, `session_id`, `device_id`.
2. `POST /auth/sessions/{session_id}/tokens` with `code_verifier` and `X-Client-Type: mobile` -> `access_token` (15 min) and `refresh_token` (7 days), both in the body.
3. `POST /auth/refresh` with `X-Client-Type: mobile`, refresh token in the body.
4. `X-Device-Id` stored beside the tokens and sent on every sign-in. MFA (`next_step: mfa`) and forced password change (`next_step: password_change`) handled as steps.

Tokens go into `@aparajita/capacitor-secure-storage` (Android Keystore). openGym's pairing code stays as a secondary way to link a second phone to a local-first account if the backend exposes it; it is not the primary path.

## Offline model

The server is the source of truth once an account is linked. The phone keeps a durable local copy and an outbox.

- **Linked to a server:** the SPA writes locally first, marks the row dirty, then pushes. Uploads carry `Idempotency-Key` as an RFC 9651 quoted string (Endurain's rule) so a retry cannot duplicate an activity. Conflicts resolve on the server's `updated_at` with `ETag`/`If-Match`; the backend has to expose both. Local data is never dropped on sign-out: it is stashed per account, which is openGym's `opengym-stash.json` behaviour.
- **No account (openGym local mode):** identical to openGym today. Data stays on the device, JSON export/import stays, media travels as a zip.

## Build, signing, distribution

- Build in **GitHub Actions** on `ubuntu-latest` (JDK 21 and the Android SDK are preinstalled): `npm ci && npm run build:mobile && ./gradlew assembleDebug`, APK as an artifact, and a draft release asset when he wants one. Private-repo free minutes cover it.
- No local build is possible on this machine: Java 11 only, no Android SDK, 1 CPU, 1 GB RAM, and AGP 8.13 needs JDK 17+. Actions is the build route, not a preference.
- Debug-signed APKs are for his phone only. A release key would be his to hold, and nothing gets published without his word.

## Licensing: what a Play Store build would mean

- Both upstreams are AGPL-3.0, so the merged source stays AGPL and, if it is ever served to other people, its source must be offered to them.
- openGym's `NOTICE.md` grants a Play/App Store exception **only to builds published by its own copyright holder**, and says in terms that it "does not extend to forks, modified versions or builds published by anyone else". A Play Store build of the merged fork is therefore a licence problem that sideloading does not have.
- openGym's exercise stills and animations are licensed to openGym by Gym visual, not AGPL. `NOTICE.md` lets a **non-commercial** fork keep them unmodified with the notice; anything else needs a licence from gymvisual.com.
- Clean position today: sideload APK, no upstream media, our own or none. A Play Store build needs his decision plus a licence answer. None of this blocks development.

## What the shell needs from the merged web app and backend

1. A static build (`dist/`) that runs from bundled assets: relative base path, routing that needs no server rewrite (hash router or in-app fallback).
2. All API calls in one client module with a runtime-configurable base URL.
3. No dependence on httpOnly cookies for the mobile client; the mobile token path above.
4. CORS that accepts the Capacitor origins (`https://localhost`, `capacitor://localhost`) on the API paths.
5. The `/api/v1` surface Endurain mobile already uses: `POST /auth/login`, `/auth/sessions/{id}/tokens`, `/auth/refresh`, `GET /activities`, `GET /activities/{id}`, multipart activity upload answering `202` with `content-location`/`retry-after`, and the job read.
6. `updated_at`/`deleted_at` on syncable entities plus `ETag`/`If-Match`, so the outbox can reconcile.

## First milestone

A debug APK that installs on his phone, boots the merged SPA in the shell, signs in to the merged backend with the mobile PKCE flow, and lists that server's activities. Until the repo exists, the shell project, the Actions workflow and the parity checklist are prepared outside it.

## Decisions for Lakshan

1. Sideload APK only, or a Play Store build later (licence answer plus the $25 fee)?
2. Exercise media: ship without openGym's media, or with his own?
3. Which phone and Android version is the target device?
