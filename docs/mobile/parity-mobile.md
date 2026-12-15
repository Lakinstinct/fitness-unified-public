# Mobile parity checklist

Status of the Android app against both upstream phone apps. Statuses mean what they say:
`done` is implemented and builds, `partial` is implemented but unverified on a device or missing a
piece, `not started` is absent. Nothing here has been checked on a real phone yet; the first
device run is the next milestone, and until it happens no item is claimed as working for him.

**Design rule (his instruction, 15 Dec 2026, emphatic):** 100% parity with openGym's design. The
merged app uses openGym's own front end: its real components, tokens, navigation, motion and screen
layouts. Every Endurain-only feature below is assembled from those same pieces. A screen that
merely resembles openGym is **not done**, and the Flutter app is a behaviour reference only.

Where the work sits: `web/` is openGym's React front end (web agent). `mobile/` is the Android
shell and the native plugins ported from openGym's app module (Android agent). An item marked
`partial` usually means the native half is in and the SPA half is not, or the reverse.

## A. Shell and platform

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| A1 | App boots the merged SPA from bundled assets, works with no network | openGym | partial | Builds with openGym's phone-flavour bundle (no service worker); not yet run on a device |
| A2 | Back button, orientation lock, text scale, system bar insets | openGym | partial | `OrientationPlugin`, `TextScalePlugin`, `MainActivity` insets ported; back button needs the SPA's router |
| A3 | Splash, launcher icon, accent theming | openGym | partial | `AccentTheme`, `AppIconPlugin`, `BarIconsPlugin`, icon aliases ported; icon artwork is still openGym's |
| A4 | Share sheet | openGym | partial | `@capacitor/share` in the shell; SPA wiring not confirmed |
| A5 | PDF print and export | openGym | partial | `PrintPlugin` ported |
| A6 | Deep links (routine links, QR/NFC entry) | openGym | not started | openGym's filters claim opengym.ch and the `opengym://` scheme, which are upstream's; needs our own domain and scheme |
| A7 | Update path for the installed APK | openGym | partial | `InstallPlugin`, `UpdateFile`, `REQUEST_INSTALL_PACKAGES` ported; the SPA's update source still points at openGym's releases |
| A8 | Notification permission asked at the right moment | Endurain | partial | `@capacitor/local-notifications` in the shell; timing is the SPA's call |

## B. Accounts and sign-in

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| B1 | Mobile PKCE login (`X-Client-Type: mobile`, session -> tokens in body) | Endurain | not started | Contract written in api-contract-needs.md; no code |
| B2 | MFA and forced password change steps | Endurain | not started | - |
| B3 | SSO/OAuth with PKCE through an in-app browser | Endurain, openGym | partial | `OidcBrowserPlugin` ported; SPA flow not built |
| B4 | Refresh in the body, `X-Device-Id` in secure storage | Endurain | not started | Secure storage plugin present |
| B5 | Local-only mode: no account, the phone is the account | openGym | partial | openGym's SPA does this already; unverified on a device |
| B6 | Pairing code to link a second device | openGym | not started | Needs the merged backend to expose the pairing endpoints |
| B7 | Account migration between servers | Endurain | not started | - |

## C. Offline, sync and data safety

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| C1 | Durable local store written after every change | openGym | partial | openGym's SPA store; unverified on a device |
| C2 | Outbox with retry and growing backoff; idempotent uploads | Endurain | not started | Needs the merged backend's `Idempotency-Key` handling |
| C3 | Connection states and the status line | openGym | partial | SPA code; needs a server to test against |
| C4 | Conflict resolution on `updated_at` / `ETag` | both | not started | Backend must expose both |
| C5 | JSON backup export/import, media as zip | openGym | partial | SPA code; `@capacitor/filesystem` and share in the shell |
| C6 | Auto-backup to Documents with 14-file prune, chosen backup folder | openGym | partial | `BackupFolderPlugin` ported |
| C7 | Unsent changes stashed per account on sign-out | openGym | partial | SPA code |
| C8 | Server tokens kept out of cloud backup and device transfer | both | done | `res/xml/backup_rules.xml`, `data_extraction_rules.xml` exclude `opengym-remote.json`, the Health Connect cache and the media folders |

## D. Strength training (openGym surface)

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| D1 | Routines, day plan, session, sets with weight and reps | openGym | partial | openGym's SPA; unverified on a device |
| D2 | Rest timer as a foreground service with tone and spoken cue | openGym | done | `RestAlertPlugin`, `RestTimerService`, `RestTone`, `SpeechCue`, `CueLines`, manifest service and receiver |
| D3 | Home-screen widget: next workout card | openGym | partial | `OpenGymWidgetProvider`, `WorkoutCard*`, `WidgetBridgePlugin`, widget layouts and `opengym_widget_info.xml` ported; needs a device to confirm the widget renders |
| D4 | Scheduled gym reminders and nudges, surviving reboot | openGym | partial | `GymReminder*`, `NudgeCheck*`, boot receiver ported; background location permission not requested yet |
| D5 | Barcode/QR scanning | openGym | partial | `GymScanService` ported and `@capacitor-mlkit/barcode-scanning` added to the shell |
| D6 | Photos and short videos of exercises | openGym | partial | `SaveImagePlugin` ported; media folder rules in the backup config |
| D7 | Health Connect read and write | openGym | partial | `HealthConnectPlugin`, `HealthRead`, `HealthWrite`, dependency and permission aliases ported; needs a device with Health Connect |
| D8 | Wear OS: session state to the watch and back | openGym | not started | `wear/` module and `WatchListenerService` not ported |
| D9 | Garmin watch link | openGym | not started | openGym builds it for Play only (Connect IQ SDK); skipped |

## E. Cardio and recording (Endurain surface)

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| E1 | Start/pause/resume/stop/discard, countdown, auto-pause, spoken countdown | Endurain | not started | Needs new SPA screens in openGym's design |
| E2 | Background GPS recording with a foreground service | Endurain | not started | openGym's `RestTimerService` is the pattern |
| E3 | BLE heart-rate, power and cadence sensors | Endurain | not started | New Capacitor BLE plugin |
| E4 | Live map with lock/heading and configurable tile server | Endurain | not started | openGym already bundles leaflet |
| E5 | GPX generation, local history, upload with retry | Endurain | not started | - |
| E6 | Server metrics read back after upload | Endurain | not started | - |
| E7 | Health Connect save of workouts with route | Endurain | not started | Write path exists in `HealthWrite`; route write not added |
| E8 | Metric/imperial units, diagnostics report | Endurain | not started | - |
| E9 | Wear OS workouts reaching the phone | Endurain | not started | - |

## F. Endurain features that arrive through the merged web UI

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| F1 | Activity list, detail with laps/sets/streams, maps | Endurain web | not started | Web agent |
| F2 | Gear tracking | Endurain web | not started | Web agent |
| F3 | Health data views | Endurain web | not started | Web agent |
| F4 | Goals | Endurain web | not started | Web agent |
| F5 | Followers and visibility | Endurain web | not started | Web agent |
| F6 | API keys with scopes | Endurain web | not started | Web agent |
| F7 | GPX/TCX/FIT import | Endurain web | not started | Web agent |
| F8 | openGym's web-only features (catalogue, coach, webhooks, exports) | openGym web | partial | openGym's SPA is in `web/`; unverified against the merged backend |

## G. Distribution and compliance

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| G1 | AGPL source offer reachable from inside the app | both licences | not started | Needs a Settings entry and a public source URL |
| G2 | Exercise media: 180 px with the notice | openGym `NOTICE.md` | done | Staged by `scripts/catalogue/stage-media.mjs`; NOTICE.md travels in the build; README records the licence limit |
| G3 | Sideload vs Play Store | - | done | Sideload only; no fee, no Play build |
| G4 | Debug APK builds and installs on his phone | - | partial | Builds in CI and locally (237 MB with animations, ~70 MB stills only); not yet installed on his device |
