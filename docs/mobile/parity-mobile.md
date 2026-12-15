# Mobile parity checklist

Status of the Android app against both upstream phone apps. Statuses mean what they say:
`done` is implemented and builds, `partial` is implemented but unverified on a device or missing a
piece, `not started` is absent, `out of scope` is decided against and owed by nobody. Nothing here has been checked on a real phone yet; the first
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
| A6 | Deep links (routine links, QR/NFC entry) | openGym | partial | The app answers its own free `fitnessunified://` scheme through the LinkEntry alias; openGym's opengym.ch and `opengym://` filters were removed because they are upstream's. The SPA has to emit the new scheme for a link to be useful |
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
| B8 | Passkey sign-in | openGym | partial | `SignInBrowser` opens the server's own page in a Custom Tab, where the browser answers the passkey for the server's domain; the way back is `fitnessunified://`. Native Credential Manager passkeys are parked: they need a stable signing key in the server's assetlinks.json (`sign-in-modes.md`) |
| B9 | Device lock before the app opens | openGym | partial | `DeviceAuthPlugin` ported (`USE_BIOMETRIC`); the SPA has to ask for it |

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
| D8 | Wear OS: session state to the watch and back | openGym | not started | Reopened on his instruction (16 Dec). Route 2 in wearables-plan.md: port `wear/`, needs a watch to test and a distribution route |
| D9 | Garmin watch link | openGym | not started | Reopened on his instruction (16 Dec). Route 3 in wearables-plan.md: Garmin Connect through the backend is the honest route, the watch app is openGym's store listing |

## E. Cardio and recording (Endurain surface)

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| E1 | Start/pause/resume/stop/discard, countdown, auto-pause, spoken countdown | Endurain | partial | Native start, pause, resume and stop exist in `ActivityRecorder`; the countdown and the screens are the SPA's. Auto-pause and the spoken announcements are **native, not the SPA's** (#24): with the screen off the WebView is frozen, so its timers and position callbacks stop, the same reason recording is native (decision 17). Both are ports from Endurain's app, which already has the detector, the thresholds and the speech. Auto-pause, the spoken announcements and the start countdown are ported and unit-tested against Endurain's own vectors (51 tests green: 12 auto-pause, 18 threshold, 8 scheduler, 8 speech, 5 countdown), and the debug APK builds. The SPA's half of all three is done: Settings → Recording (`views/RecorderSettings.jsx`, `lib/recorder-settings.js`) decides auto-pause and its delay, the announcements (distance or time, how often, pace or speed, lowered music, a preview of the sentence) and the countdown, and saves each change as it is made; `views/Record.jsx` hands them over in the one shape `start()` takes, with every localized string, and speaks in the profile's units (15 tests: 8 on the settings, 7 on the screen). The device run is what remains |
| E2 | Background GPS recording with a foreground service | Endurain | partial | `ActivityRecorderPlugin` and `RecordingService`: location foreground service, points spooled to disk, distance, paused time, auto-pause, spoken announcements, start countdown, barometric elevation gain. GPX and upload are the SPA's |
| E3 | BLE heart-rate, power and cadence sensors | Endurain | partial | `HeartRateSensorPlugin` reads the standard Heart Rate profile, and now power (0x1818) and cadence (0x1816/0x1814) too, ported from upstream with its vectors: 22 decoder tests green, points carry `hr`, `power` and `cadence`. Needs a power meter and a cadence sensor on his bike to prove on hardware (#5) |
| E4 | Live map with lock/heading and configurable tile server | Endurain | not started | openGym already bundles leaflet |
| E5 | GPX generation, local history, upload with retry | Endurain | not started | The recorder hands over every field a GPX 1.1 track needs; the builder, the local history and the upload queue are the SPA's |
| E6 | Server metrics read back after upload | Endurain | not started | - |
| E7 | Health Connect save of workouts with route | Endurain | not started | Write path exists in `HealthWrite`; route write not added |
| E8 | Metric/imperial units, diagnostics report | Endurain | not started | - |
| E9 | Wear OS workouts reaching the phone | Endurain | not started | Follows D8 |

## J. Share card (FitShare parity, his order of 16 Dec 2026)

He asked for FitShare's feature set first, exactly as it is, before anything of our own. Both of its
formats are parity; the camera is not part of it (#21).

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| J1 | Image card: 1080x1920 story and 1080x1350 feed, four layouts, 13 stats, colour and darkening, photo treatments, toggles, looks and their history | FitShare | not started | Renderer is the SPA's (#19). The device half is gallery save and share sheet, both already in the build |
| J2 | Video story: 1080x1920 MP4 from a picked clip with the card overlaid, silent by default, the clip's own sound optional | FitShare | not started | **Part of parity, sequenced second.** Needs one native plugin over Media3 Transformer (#22); its overlay is the same PNG J1 produces |
| J3 | Camera capture and effects beyond FitShare's set | ours | not started | After parity, not part of it (#21). `getUserMedia` is already proven in this WebView by openGym's progress-photo camera |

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

## H. Wearables (reopened on his instruction, 16 Dec 2026)

He named Wear OS, Garmin, Fitbit and Xiaomi. The routes and their real costs are in
`wearables-plan.md`; the short version:

| # | Route | Covers | Status | Cost and what it needs from him |
|---|---|---|---|---|
| H1 | Health Connect (already ported) | Fitbit, Xiaomi, Samsung, most Android watches | partial | SPA screens plus one verification pass. Needs the vendor app's Health Connect sync on, nothing paid |
| H2 | Wear OS watch app | Wear OS watches | not started | 2-3 days of porting, and a watch to test on. Distribution is Play (fee, review, licence wall) or adb sideload (free, manual) |
| H3 | Garmin Connect through the backend | Garmin watches and bike computers | not started | Backend module already exists in Endurain. Needs Garmin developer programme approval, which is his to obtain |
| H4 | Garmin Connect IQ watch app | Garmin watches, on the wrist | not started | openGym's store listing is theirs; ours would need our own developer account, review, or a sideloaded build with our own key |

## G. Distribution and compliance

| # | Item | Source | Status | Evidence / gap |
|---|---|---|---|---|
| G1 | AGPL source offer reachable from inside the app | both licences | not started | Needs a Settings entry and a public source URL |
| G2 | Exercise media: 180 px with the notice | openGym `NOTICE.md` | done | Staged by `scripts/catalogue/stage-media.mjs`; NOTICE.md travels in the build; README records the licence limit |
| G3 | Sideload vs Play Store | - | done | Sideload only; no fee, no Play build |
| G4 | Debug APK builds and installs on his phone | - | partial | Builds in CI and locally (237 MB with animations, ~70 MB stills only); not yet installed on his device |
