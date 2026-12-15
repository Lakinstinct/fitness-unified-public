# Native capability contract

What the merged SPA may call, and what it must not assume. Every entry is a Capacitor plugin inside
`mobile/`. **Status today:** the six plugins marked *shipped* are in the build. Everything under
*planned* is not written yet and must not be called until it is.

## Shipped in the shell now

| Plugin | JS import | Methods the app uses | Notes |
|---|---|---|---|
| App | `@capacitor/app` | `getInfo()`, `addListener('backButton')`, `addListener('appStateChange')` | Back button must be handled by the SPA router, or Android closes the app on the first press. |
| Secure storage | `@aparajita/capacitor-secure-storage` | `set(key, value, convertDate)`, `get`, `remove`, `keys()` | Android Keystore-backed. This is the **only** place a session token may live. Not backed up. |
| Filesystem | `@capacitor/filesystem` | `writeFile`, `readFile`, `mkdir`, `readdir`, `deleteFile` | `Directory.Data` is app-private. `Directory.Library` holds `fu-media/` (photos, videos) and is excluded from cloud backup. |
| Local notifications | `@capacitor/local-notifications` | `checkPermissions`, `requestPermissions`, `schedule`, `cancel` | `POST_NOTIFICATIONS` is declared. Ask at the moment the user first needs a reminder, never at launch. |
| Share | `@capacitor/share` | `share({ title, text, url, files })` | Used for backup export and sharing a routine or workout. |
| Splash screen | `@capacitor/splash-screen` | `hide()` | Call `hide()` once the first screen has painted, not on load. |

## Storage names the shell already depends on

The SPA is openGym's own front end, so the names that matter today are openGym's. The Android backup
rules exclude both schemes until the merged SPA settles on one:

- `opengym-remote.json`: openGym's server session and token. Excluded from cloud backup and from
  device transfer, so a restored phone signs in again. Never let this file into a backup.
- `opengym-health.json`, `opengym-health.next.json`: what was read from Health Connect. Same rule.
- `opengym-media/` and `fu-media/`: photos and short videos of exercises. Excluded from cloud
  backup because a whole backup is dropped past 25 MB, kept for device transfer.
- `fu-session.json`: the name the shell's own session file would use if the SPA stops using
  openGym's. Same treatment.

## Planned, not written yet

Ported from openGym's `frontend/android`, one at a time, each only when a screen needs it:

| Capability | Source in openGym | Used by |
|---|---|---|
| Health Connect read and write | `HealthConnectPlugin`, `HealthRead`, `HealthWrite` | strength sessions, cardio workouts |
| Rest timer as a foreground service, tone and spoken cue | `RestTimerService`, `RestAlert`, `SpeechCue`, `ReminderSoundPlugin` | workout screen |
| Home-screen widgets | `OpenGymWidgetProvider`, `WidgetBridgePlugin`, `WorkoutCard` | next-workout card |
| Scheduled reminders and nudges | `GymReminder`, `NudgeCheck`, boot receivers | training reminders |
| Wear OS bridge | `WatchBridgePlugin`, `WatchListenerService`, `wear/` module | watch session control |
| Garmin Connect IQ link | `GarminLink`, `GarminMessages` | Garmin watches |
| Self-update for a sideloaded APK | `InstallPlugin`, `UpdateFile` | updates without a store |
| PDF print and share | `PrintPlugin` | workout and plan export |
| Barcode and QR scanning | `GymScanService`, ML Kit plugin | equipment QR |
| NFC tags | `NfcTagsPlugin` | gym equipment stickers |
| BLE sensors (heart rate, power, cadence) | none in openGym; Endurain's Flutter app is the reference | cardio recording |
| Background GPS recording with a foreground service | openGym's `RestTimerService` is the service pattern | cardio recording |

## What the SPA must not do

- Do not use passkeys or WebAuthn: the app runs at the WebView's own origin and WebAuthn cannot work there. Mobile sign-in is the server's PKCE flow.
- Do not rely on httpOnly cookies for the session on mobile: the refresh token comes back in the body and lives in secure storage.
- Do not read or write files outside `Directory.Data` and `Directory.Library`.
- Do not call a plugin that is not in the shipped table above without telling the Android agent first; it will throw and leave a screen dead.
