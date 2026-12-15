# Android patch v2.4 - auto-pause, announcements, countdown and BLE power/cadence are ports from Endurain

Docs only. No code, no build change, no new APK. Contains the v2.2 and v2.3 doc state.

## What changed

- `docs/mobile/decisions.md`: decision 22 rewritten. Auto-pause, voice announcements, the start
  countdown and BLE power/cadence already exist in Endurain's own phone app, so they are ports from
  it rather than designs borrowed from FitoTrack. FitoTrack contributes only what Endurain lacks.
- `docs/mobile/parity-mobile.md`: E1 and E3 corrected to say where the work actually comes from.

## Why

He asked whether Endurain's phone app already had some of this. It has all of it, in
`endurain-project/endurain-flutter` v0.13.0 (commit f229835, AGPL-3.0):

- `MovementAutoPauseDetector` with a configurable delay, 5 s by default, and shared vectors.
- `AnnouncementThresholdCalculator`, `AnnouncementScheduler`, `AnnouncementSpeechBuilder` and a
  `TextToSpeech` announcer that ducks other audio, with per-activity intervals (1 km, 5 km for rides,
  5 min on time), clamped, and a durable index so a threshold never repeats.
- A native start countdown with a wake lock and spoken cues.
- GATT clients for heart rate 0x180D, cycling power 0x1818, cycling speed and cadence 0x1816 and
  running speed and cadence 0x1814, with shared vector files.

Same licence as ours, so the Kotlin ports directly. What we write is the Capacitor plumbing and the
SPA settings screens. FitoTrack is left with the two things upstream has neither of: barometric
elevation and step counting, both optional.

Issue #24 carries the amendment, and #5 (power and cadence) now records that upstream already has the
clients and the vectors, so the remaining gate there is hardware.

## Files

- `docs/mobile/decisions.md`
- `docs/mobile/parity-mobile.md`
