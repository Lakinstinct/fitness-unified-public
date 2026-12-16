# Android patch v2.13 - start-time readiness, and the resume that runs his start

Code plus docs, on top of v2.12. 88 app tests green, debug APK builds.

## What changed from v2.12

- **No check at app open.** The shell never checks or shows anything on its own; browsing is untouched.
- `startReadiness({ sensors })` answers, in one call, what a start needs:
  `{ ready, blockers: ['location_off' | 'location_imprecise' | 'bluetooth_off'], locationEnabled,
  precise, permission, bluetoothEnabled, needsSensors }`. Location for every activity, precise accuracy
  for a usable track, Bluetooth only when a bound power meter, cadence sensor or strap is named.
- `openBluetoothSettings()` for the sensor case, beside `openLocationSettings()`.
- A `resumed` event fires whenever the app comes back to the front, carrying the same readiness object.
  That is what lets the page run the start he asked for once he returns from the settings screen, and
  what makes the flow survive Android killing the page in the background.
- `start()` still never fails on a switch being off, and the location fields still ride on every
  snapshot.

## The flow this gives the SPA

1. He taps start for an activity.
2. The page calls `startReadiness({ sensors })`.
3. If `ready`, start as normal.
4. If not, show one popup naming the blocker with a button to the matching settings screen, and remember
   the activity he asked for. Dismissing cancels it.
5. On `resumed`, check again and run the remembered start if it is now satisfied. Nothing is shown to him
   while he browses.
