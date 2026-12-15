# Mobile parity checklist

Every item is either **not started**, **partial** or **done**. Nothing is done yet. The shell project exists and builds an APK, but no feature below is implemented. Items are grouped by where the requirement comes from: openGym's phone app (its React SPA in a Capacitor shell) or Endurain's phone app (endurain-flutter v0.13.0).

**Design rule (his instruction, 15 Dec 2026, emphatic):** 100% parity with openGym's design. The merged app uses openGym's own front end: its real components, tokens, navigation, motion and screen layouts. Every Endurain-only feature below is assembled from those same pieces. A screen that merely resembles openGym is **not done**, and the Flutter app is a behaviour reference only, never a look to copy.

Status legend: `-` not started, `~` partial (scaffolded or upstream piece reused but not wired), `x` done and checked on a device.

## A. Shell and platform

| # | Item | Source | Status |
|---|---|---|---|
| A1 | App boots the merged SPA from bundled assets, works with no network | openGym | - |
| A2 | Android back button, orientation lock, text scale, system bar insets | openGym (`OrientationPlugin`, `TextScalePlugin`, system-bars) | - |
| A3 | Splash screen, launcher icon, accent theming | openGym (`SplashScreen`, `AppIconPlugin`, `AccentTheme`, `BarIconsPlugin`) | - |
| A4 | Share sheet for routines, workouts, backups | openGym (`@capacitor/share`) | - |
| A5 | PDF print/export of a workout or plan | openGym (`PrintPlugin`) | - |
| A6 | Deep links into the app (routine links, QR/NFC entry) | openGym intent filters | - |
| A7 | Update path for the installed APK | openGym (`InstallPlugin`, sideload channel) | - |
| A8 | Notification permission asked at the right moment, not at launch | Endurain mobile | - |

## B. Accounts and sign-in

| # | Item | Source | Status |
|---|---|---|---|
| B1 | Mobile PKCE login (`X-Client-Type: mobile`, session -> tokens in body) | Endurain | - |
| B2 | MFA step and forced password change step | Endurain | - |
| B3 | SSO/OAuth with PKCE through an in-app browser | Endurain, openGym (`OidcBrowserPlugin`) | - |
| B4 | Refresh in the body, `X-Device-Id` kept in secure storage | Endurain | - |
| B5 | Local-only mode: no account, the phone is the account | openGym | - |
| B6 | Pairing code to link a second device | openGym (`/api/pair/create`, `/api/pair/redeem`) | - |
| B7 | Account migration between servers | Endurain (`account_migration`) | - |

## C. Offline, sync and data safety

| # | Item | Source | Status |
|---|---|---|---|
| C1 | Durable local store written after every change | openGym (`opengym-state.json`) | - |
| C2 | Outbox with retry and growing backoff; idempotent uploads | Endurain (`Idempotency-Key`) | - |
| C3 | Connection states and the status line on every screen | openGym | - |
| C4 | Conflict resolution on `updated_at` / `ETag` | both (needs backend) | - |
| C5 | JSON backup export/import, media as zip | openGym | - |
| C6 | Auto-backup to Documents with 14-file prune, plus a chosen backup folder | openGym (`BackupFolderPlugin`) | - |
| C7 | Unsent changes stashed per account on sign-out | openGym (`opengym-stash.json`) | - |

## D. Strength training (openGym surface)

| # | Item | Source | Status |
|---|---|---|---|
| D1 | Routines, day plan, workout session, sets with weight and reps | openGym | - |
| D2 | Rest timer as a foreground service with tone and spoken cue | openGym (`RestTimerService`, `RestAlert`, `SpeechCue`) | - |
| D3 | Home-screen widget: next workout card | openGym (`OpenGymWidgetProvider`, `WorkoutCard`) | - |
| D4 | Scheduled gym reminders and nudges, surviving reboot | openGym (`GymReminder`, `NudgeCheck`, boot receivers) | - |
| D5 | Barcode/QR scanning from the app | openGym (`GymScanService`, ML Kit) | - |
| D6 | Photos and short videos of exercises, kept on the phone and synced | openGym | - |
| D7 | Health Connect read and write of strength sessions | openGym (`HealthConnectPlugin`) | - |
| D8 | Wear OS: session state to the watch and back | openGym (`WatchBridgePlugin`, `wear/`) | - |
| D9 | Garmin watch link | openGym (`GarminLink`, Connect IQ SDK) | - |

## E. Cardio and recording (Endurain surface)

| # | Item | Source | Status |
|---|---|---|---|
| E1 | Start/pause/resume/stop/discard with countdown, auto-pause, spoken countdown | Endurain | - |
| E2 | Background GPS recording with a foreground service | Endurain | - |
| E3 | BLE heart-rate, power and cadence sensors | Endurain (`sensors`) | - |
| E4 | Live map with lock/heading and a configurable tile server | Endurain (`map`) | - |
| E5 | GPX 1.1 generation, local history in SQLite, upload with retry | Endurain | - |
| E6 | Server metrics read back after upload; device values kept on failure | Endurain | - |
| E7 | Health Connect save of workouts with route, with retry | Endurain | - |
| E8 | Metric/imperial units, local diagnostics report | Endurain | - |
| E9 | Wear OS workouts reaching the phone | Endurain (`watch`) | - |

## F. Endurain features that arrive through the merged web UI

These need no separate mobile build if the merged SPA has them; on the phone they are shell work only.

| # | Item | Source | Status |
|---|---|---|---|
| F1 | Activity list, detail with laps/sets/streams, maps | Endurain web | - |
| F2 | Gear tracking | Endurain web | - |
| F3 | Health data views | Endurain web | - |
| F4 | Goals | Endurain web | - |
| F5 | Followers and visibility | Endurain web | - |
| F6 | API keys with scopes | Endurain web | - |
| F7 | GPX/TCX/FIT import | Endurain web | - |
| F8 | openGym's web-only features (catalogue, coach, webhooks, exports) | openGym web | - |

## G. Distribution and compliance

| # | Item | Source | Status |
|---|---|---|---|
| G1 | AGPL source offer reachable from inside the app | both licences | - |
| G2 | Exercise media question settled (no upstream media unless licensed) | openGym `NOTICE.md` | - |
| G3 | Sideload vs Play Store decided | - | - |
| G4 | Debug APK builds in CI and installs on his phone | - | - |
