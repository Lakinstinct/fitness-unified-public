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

## Two API namespaces

openGym's own screens call `/api`, which the merged backend keeps as a compatibility layer so the
vendored front end runs unmodified. New screens call the merged `/api/v1`. Both are deliberate. A
phone with no server configured calls neither: openGym's local mode is the whole app in that case.


## Health Connect, exact (`HealthConnect`, ported from openGym)

This is the route that covers Fitbit, Xiaomi, Samsung and most Android watches: their apps write
into Health Connect and the app reads the same store. The contract below is read from
`HealthConnectPlugin.java`, not from memory. Do not build a screen against anything not listed here.

### Errors, on every method

- `unavailable`: Health Connect itself is not usable on this phone. Show nothing Health-related.
- `permission`: a permission the call needed is not granted. Show the allow prompt, not an error.
- `failed`: anything else. Show a short "Health Connect did not answer" and offer a retry.

### `status()` -> what the screen needs first

```
{ status: 'available' | 'update' | 'missing' | 'unsupported',
  granted: boolean,            // both write permissions held
  calories: boolean,           // the optional calorie-write permission held
  read: { heartRate, weight, history, body, vitals, exercise: boolean },
  history: boolean,            // whether this Health Connect offers the history permission at all
  available: ['heartRate', 'weight', 'bodyFat', 'leanMass', 'boneMass', 'bodyWater', 'bmr',
              'sleep', 'restingHeartRate', 'hrv', 'steps', 'exercise', 'history'] }
```

- `available`: the normal case; everything below works.
- `update`: Health Connect is installed but needs an update. Offer a button that opens its store
  page (`openSettings()` does that for this case).
- `missing`: Android 13 or lower with no Health Connect app. Offer to install it; `openSettings()`
  opens its store page.
- `unsupported`: the phone has no Health Connect at all (some Android Go builds). Hide the feature.
- `available` lists only the read names this build declares in its manifest, so a screen must render
  only those. Never ask for a name that is not in it.
- When `status` is anything other than `available`, the body carries only `status`, `granted: false`
  and `available`. `calories`, `read` and `history` are absent, so a screen must not read them
  before it has checked `status`, or it reads `undefined` on exactly the phones that need the
  fallback screen.

### `requestPermissions({ read: ['heartRate', ...] })`

Shows Health Connect's own permission sheet and resolves with the same three fields as `status` but
no `status`, `history` or `available`:

```
{ granted: boolean, calories: boolean, read: {...} }
```

A partial grant is normal: the user can allow weight and refuse sleep. Re-read the fields and show
what stands. If nothing was left to ask (all already decided), it answers at once with the current
state instead of opening a sheet.

### Reads

| Method | Argument | Resolves with |
|---|---|---|
| `readHeartRate({ from, to })` | ms epoch, `to > from` | `{ samples: [[t, bpm], ...], origins: [package, ...] }` |
| `readWeights({ since })` | ms epoch | `{ records: [{ t, kg, id, origin, clientId }] }` |
| `readBody({ since })` | ms epoch | `{ records: [{ kind: 'fat'\|'lean'\|'bone'\|'water'\|'bmr', t, v, id, origin, clientId }] }` (`v` is % for fat, kg for the masses, kcal/day for bmr) |
| `readVitals({ from })` | ms epoch, local midnight | `{ sleep: [[start, end, awake]], rhr: [{ t, v }], hrv: [{ t, v }], steps: [{ d: 'YYYY-MM-DD', n }], hrvKind: 'rmssd' }` |
| `readWorkouts({ since })` | ms epoch | `{ records: [{ id, sport, start, end, title?, origin, clientId? }] }` |

Every read returns only the kinds whose permission was granted, so an empty array can mean "not
granted" as easily as "no data". Read `status().read` to tell them apart.

### Writes and deletes

- `write({ sessions: [...], weights: [...] })` -> `{ skipped: [id...], failed: [id...] }`. Records
  that Health Connect refuses are listed rather than failing the whole batch. Both lists must be
  kept as written, or a bad record is retried on every sync.
- `remove({ sessions: [clientId...], weights: [clientId...] })` -> resolves with nothing. A
  session's calorie record is removed with it when the calorie permission is held.
- `openSettings()` -> opens Health Connect's own screen for what apps wrote, or its store page on
  Android 13 and lower. Use it wherever the UI says "manage in Health Connect".

### What the screen must show per state

| State | What the user sees |
|---|---|
| `unsupported` | nothing; the Health Connect section is absent |
| `missing` | one line and a button that opens the store page through `openSettings()` |
| `update` | the same, worded as an update |
| `available`, nothing granted | the feature described in one sentence and an Allow button |
| `available`, some granted | what is on, what is off, and a way to change it (`requestPermissions` again) |
| `permission` error mid-use | the allow prompt, with the reason it is needed |


## Cardio recording, exact (`ActivityRecorder`, written for this fork)

Endurain's phone app records runs and rides natively. A WebView cannot: Android freezes it when the
screen goes off, and positions stop arriving. This plugin is the native half; building the GPX and
uploading it is the SPA's half.

```
available()                    -> { gps: boolean, backgroundLocation: boolean }
check()                        -> { recording, paused, pausedBy, warmingUp, countdownSeconds,
                                   countdownRemainingSeconds, autoPauseEnabled,
                                   autoPauseDelaySeconds, announcementsEnabled, type, points,
                                   distanceM, durationMs, startedAt, pending, permission }
requestPermission()            -> resolves, or rejects with code 'permission'
start({ type, autoPause, announcements, countdown })  -> same object as check()
pause() / resume() / stop()    -> same object as check()
setAutoPause({ enabled, delaySeconds })  -> same object as check()
setAnnouncements({ announcements })      -> same object as check()
previewAnnouncement({ announcements })   -> { text }   // the sentence a real one would say
takePoints()                   -> { points: [ { t, lat, lon, alt?, speed?, acc?, provider?, hr? } ] }
state()                        -> same object as check(), without draining
```

- `autoPause` is `{ enabled, delaySeconds }`, both optional; the delay is clamped to 1 s to 600 s and
  defaults to 5 s. `setAutoPause` changes it mid-recording, and turning it off while it is holding
  the recording paused resumes the recording.
- `pausedBy` is `"auto"` when the recorder paused itself, `"user"` when the page did, and null while
  running. The page should show "Auto-paused" for the first and its own pause state for the second.
- An automatic pause is back-dated to when movement stopped, so the stillness delay is not counted as
  recorded time, and the fix that resumes the recording is kept as the start of a new track segment.

- `type` is whatever Endurain names the sport (`run`, `ride`, `walk`, `hike`); it is carried through
  untouched.
- `takePoints()` hands over the points not yet drained, oldest first, and forgets them. Points also
  go to a file in the app's own storage as they arrive, so a killed process does not lose the run.
- Fixes worse than 50 m accuracy are dropped, and steps under 1.5 m do not add distance, so a
  stationary phone does not creep. `distanceM` is the track the service measured, not a guess.
- `durationMs` excludes paused time.
- A foreground service with a notification runs throughout, typed `location`. It needs the location
  permission, and on Android 13+ the notification permission for that notification to be visible.
- Nothing leaves the phone from here. The page turns the points into GPX 1.1 and uploads it.
- `state()` also carries `spoolFile`, the path of the JSON-lines file every point is appended to as
  it arrives. If Android kills the process mid-run, the page can read that file and rebuild the
  track instead of losing it.

### Starting an activity: what it needs, and the popup when something is off

Two different questions, and the app has to ask both: the **permission** is the app's, and the
**switch** is the phone's. The app cannot turn the switch on; it can only take the user to it.

```
startReadiness({ sensors })  -> { ready, blockers: ['location_off' | 'location_imprecise' | 'bluetooth_off'],
                                  locationEnabled, precise, permission, bluetoothEnabled, needsSensors }
locationState()              -> { enabled, gpsEnabled, networkEnabled, permission, precise }
openLocationSettings()       -> opens the phone's location screen
openBluetoothSettings()      -> opens the phone's Bluetooth screen
R.addListener('resumed', ...) // the app came back to the front
```

- **The check happens when he starts an activity, not when the app opens.** Browsing is never
  interrupted: nothing is checked or shown until a start is tapped.
- `startReadiness({ sensors })` answers in one call what that activity needs. Location is needed for
  every activity, precise accuracy for a usable track, and Bluetooth only when `sensors` names a bound
  power meter, cadence sensor or strap. `blockers` is the list to name in the popup, and `ready` is
  whether it can go ahead.
- **`start()` never fails because a switch is off.** It starts, records nothing until location is on,
  and the snapshot says `locationEnabled: false`.
- The popup names the missing piece and has one button to the matching settings screen. The page keeps
  the start he asked for, listens for `resumed`, checks again, and runs that start when it is satisfied;
  dismissing the popup simply cancels it.
- `locationEnabled`, `gpsEnabled` and `networkEnabled` also ride on every `check()`/`state()` snapshot,
  so a page already polling does not need a second call.
- The popup itself belongs to the shared SPA code, not the shell, because the web app has the same
  problem in a browser and must show the same thing.

### Auto-pause, and where it comes from

The detector is a port of Endurain's phone app (`MovementAutoPauseDetector`, endurain-flutter
v0.13.0, commit f229835, AGPL-3.0), kept line for line in behaviour: a fix counts as movement when
its own reported speed is at least 0.6 m/s, or, with no reported speed, when the displacement since
the last reliable fix clears both fixes' combined accuracy radius and moves at least that fast. A fix
worse than 30 m accuracy is never movement and is never remembered. Resuming needs three consecutive
moving fixes. `AutoPauseDetectorTest` runs the nine shared vector cases from that repository
(`test/fixtures/movement_auto_pause_vectors.json`), so our implementation cannot drift from theirs.

The detector runs on every fix, coarse ones included, while points are still only recorded when the
fix is good enough and the recording is running.

### The start countdown

```
await R.start({ type: 'run', countdown: {
  seconds: 10,             // 0 or absent means the recording starts at the tap; otherwise 3 to 60
  cueTemplate: '{seconds}',// spoken for each of the last three seconds
  startCue: 'Go',          // spoken when the recording begins
  voice: true,
  languageTag: 'en-GB' } })
```

- The countdown runs **in the service**, not in the page, for the same reason the recording does:
  Android freezes the WebView within seconds of the app going to the background, which would stall a
  page-driven countdown. The service is already a location foreground service, so the countdown cannot
  be killed either.
- The GPS runs throughout it and every fix is dropped: the recording has not begun. Nothing is stored,
  and `durationMs` stays 0 until the countdown ends.
- The seconds shown are the time left rounded up, so 1 stays on screen until the very end and 0 only
  once it has passed. `countdownRemainingSeconds` in the snapshot follows the same rule, so the page
  can show the number without its own timer.
- Only the last three seconds are spoken, once each, then `startCue`.
- The recording clock starts when the countdown ends, so the countdown is never part of the activity.
- `pause()` during the countdown cancels it and leaves the recording paused; `stop()` ends everything.
- The notification says "Starting your activity" while the countdown runs.

### Spoken progress announcements

Ported from Endurain's phone app (`AnnouncementThresholdCalculator`, `AnnouncementScheduler`,
`AnnouncementSpeechBuilder`, endurain-flutter v0.13.0, commit f229835, AGPL-3.0). The design is
theirs and it fits us: **the page supplies every localized string once, and the native side only
substitutes values.** That is what lets a recording keep announcing while the WebView is frozen, and
what keeps translations in the SPA where the rest of them live.

```
await R.start({
  type: 'run',
  announcements: {
    enabled: true,
    languageTag: 'en-GB',          // required; without it announcements are off
    intervalUnit: 'distance',      // or 'time'
    distanceIntervalMeters: 1000,  // clamped 100 to 50000
    timeIntervalSeconds: 300,      // clamped 60 to 3600
    useImperialUnits: false,
    metric: 'pace',                // or 'speed'
    distanceUnitTemplate: '{value} km',
    metricUnitTemplate: '{value} min/km',
    metricLabel: 'Pace',
    messageTemplate: '{distance} in {duration}, {lapMetric} for the last lap, {overallMetric} overall',
    autoPausedMessage: 'Paused',
    autoResumedMessage: 'Resumed',
    noPaceMessage: 'no pace',
    duckOtherAudio: true
  }
})
await R.setAnnouncements({ announcements: { ... } })   // change mid-recording
await R.previewAnnouncement({ announcements: { ... } }) // -> { text }
```

- `{value}` in the unit templates is the number; `{distance}`, `{duration}`, `{lapMetric}` and
  `{overallMetric}` in the message template are the fragments. Nothing else is interpreted, so a
  translation can put them in any order.
- `{distance}` already carries its unit ("1.0 km"), `{duration}` is a clock ("12:34" or "1:02:05"),
  `{lapMetric}` is the stretch since the last announcement and `{overallMetric}` is the whole
  recording, each as "Pace 5:32 min/km" or "Speed 28.4 km/h".
- Pace slower than 0.25 m/s speaks `noPaceMessage` instead of a number.
- Decimal separators follow `languageTag`, so German says "1,5 km" rather than "1.5", which a speech
  engine would read as fifteen.
- The instant announced is the threshold instant, interpolated between fixes, so "every 1 km" does not
  drift on a slow GPS rate. A gap that skips several milestones announces only the latest, and no
  milestone is ever repeated, including across a process restart.
- A time-based schedule keeps announcing while standing still; a distance-based one says nothing on
  the clock.
- Speech goes through openGym's own voice path (`SpeechCue`), which queues lines instead of
  interrupting and ducks other audio while speaking, so music dips rather than stopping.
- Announcements are on the recording service, so they run with the screen off. Nothing is spoken
  before the first fix that has a position to measure from.

### Steps during a recording

Ours, from FitoTrack's approach: their app runs a small foreground service on the step counter, and
ours needs no service of its own because the recorder already is one.

- `TYPE_STEP_COUNTER` counts since the phone booted, so a recording counts the difference from its own
  baseline. The first reading only sets the baseline, and a counter that goes backwards (a reboot
  mid-recording) starts a new baseline instead of subtracting.
- On Android 10 and later this needs `ACTIVITY_RECOGNITION`. `requestStepPermission()` asks for it;
  denial is not a failure, the recording simply has no step count.
- Each point carries `steps` (cumulative for the recording) once the count is above zero, and the
  snapshot carries `stepSensor` and `steps`.
- Worth having because a treadmill walk has no GPS to infer movement from and the share card shows
  steps. If Health Connect's numbers for the period prove good on his phone, this is the cheaper route
  that needs no health permission.

### Barometric elevation

Ours, not a port: neither upstream reads a pressure sensor. The recording service listens to
`TYPE_PRESSURE` when the phone has one, converts each reading to altitude with the standard
atmosphere, and accumulates climb and descent with a 3 m gate so a wobbling sensor does not invent
elevation. The gate is the whole point: GPS altitude on a wooded walk reports tens of metres of climb
on flat ground, and a raw barometer does the same without one.

- Each point carries `baroAlt` (metres) and `pressure` (hPa) when a barometer is present.
- The snapshot carries `barometer` (whether the phone has one), `elevationGainM`, `elevationLossM` and
  the live `baroAltitudeM`.
- The altitude number is only good for changes, not absolute height: it assumes standard sea-level
  pressure, so weather moves it by tens of metres over a day. Climb and descent are differences, so
  that drift cancels.
- No permission is needed for the pressure sensor, and nothing is asked of the user.

### Power and cadence, in the same plugin

The same plugin carries a ride's power meter and cadence sensor, because they share the scan, the
permission and the connection handling. Decoding is ported from Endurain's app (`BleParsers`,
`SensorReadings`) and tested against its own vector files.

```
scanSensors({ kind, timeoutMs })        -> { kind, devices: [ { id, name } ] }  // kind 'power' | 'cadence'
connectSensor({ id, kind })             -> { kind, id, name }
sensorStatus()                          -> { power: { connected, name, watts },
                                             cadence: { connected, name, rpm } }
disconnectSensor({ kind })              -> resolves
```

- Power: Cycling Power Measurement, 0x2A63 on 0x1818. Negative power (some trainers report it while
  coasting) reads as 0.
- Cadence: CSC Measurement 0x2A5B on 0x1816, or RSC Measurement 0x2A53 on 0x1814 for a foot pod. CSC
  cadence is derived by differencing the crank counters, so a rider who stops pedalling gets 0 rpm
  after 2.5 s rather than the last pedalling cadence, and the counters wrapping at 65536 does not
  produce a nonsense number.
- A reading older than 5 s reads as null and is not stamped onto points, so a sensor that goes out of
  range does not keep writing its last value into the ride.
- Each point carries `power` and `cadence` alongside `hr`, and the recording snapshot carries the live
  `watts` and `rpm`.
- Events for the page: `sensorConnected`, `sensorDisconnected`, `power`, `cadence`.

## Bluetooth heart rate, exact (`HeartRateSensor`, written for this fork)

The standard Heart Rate profile, so a chest strap or armband that speaks it works with no vendor
SDK. The reading is also attached to the recording's points as `hr`, so a track carries its heart
rate without the page joining two streams.

```
available()                    -> { ble: boolean, enabled: boolean, permission, connected }
requestPermission()            -> resolves, or rejects with code 'permission'
scan({ timeoutMs })            -> { devices: [ { id, name } ] }   // only straps that advertise HR
connect({ id })                -> { id, name, connected }
status()                       -> { connected, name, bpm }
disconnect()                   -> resolves
addListener('heartRate', ...)  -> { bpm, t }
addListener('connected', ...)  -> { connected, name }
addListener('disconnected', ...)-> { reason }
```

Errors: `permission`, `unavailable` (no Bluetooth, or it is off). A strap that advertises no services
will not appear in `scan`; that is deliberate, so the list is straps and not every device in range.

## What the SPA must not do

- Do not use passkeys or WebAuthn: the app runs at the WebView's own origin and WebAuthn cannot work there. Mobile sign-in is the server's PKCE flow.
- Do not rely on httpOnly cookies for the session on mobile: the refresh token comes back in the body and lives in secure storage.
- Do not read or write files outside `Directory.Data` and `Directory.Library`.
- Do not call a plugin that is not in the shipped table above without telling the Android agent first; it will throw and leave a screen dead.
