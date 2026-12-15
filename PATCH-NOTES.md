# Android patch v2.5 - auto-pause, first piece of issue #24

Code plus docs. Auto-pause is ported from Endurain's phone app, unit-tested against Endurain's own
shared vectors, and the debug APK builds. It has **not** run on the phone yet, so it is not done.

## Files

- `app/src/main/java/app/fitnessunified/AutoPauseDetector.java` (new): the port. Pure JVM, no Android
  types, so the vectors run as a plain unit test.
- `app/src/test/java/app/fitnessunified/AutoPauseDetectorTest.java` (new): the nine shared vector
  cases from endurain-flutter `test/fixtures/movement_auto_pause_vectors.json`, plus three checks of
  our own (back-dating, reset, the distance formula). 12 tests, all green.
- `app/src/main/java/app/fitnessunified/RecordingService.java`: feeds every fix to the detector, pauses
  and resumes itself, back-dates the pause to when movement stopped, starts a new track segment on
  resume, and reports the state.
- `app/src/main/java/app/fitnessunified/ActivityRecorderPlugin.java`: `start({ type, autoPause })` and
  a new `setAutoPause({ enabled, delaySeconds })`.
- `app/src/main/res/values/strings.xml`: "Recording auto-paused" for the notification.
- `docs/mobile/capability-contract.md`: the exact plugin contract, and where the detector comes from.
- `docs/mobile/parity-mobile.md`: E1 says what is now ported and what remains.

## The JS contract for the SPA

```
await R.start({ type: 'run', autoPause: { enabled: true, delaySeconds: 5 } })
await R.setAutoPause({ enabled: false })   // off mid-run; if it was holding the run paused, this resumes
const s = await R.state()
// s.pausedBy is "auto" | "user" | null; s.autoPauseEnabled and s.autoPauseDelaySeconds are the setting
```

The delay is clamped to 1 s to 600 s, default 5 s. Show "Auto-paused" when `pausedBy === "auto"`, so
the user knows the phone did it and that moving again will start the recording.

## Behaviour, from Endurain

- Moving means a reported speed of at least 0.6 m/s, or, without a reported speed, displacement that
  clears both fixes' combined accuracy radius and moves at least that fast.
- A fix worse than 30 m accuracy never counts as movement and is never remembered.
- Three consecutive moving fixes resume the recording.
- An automatic pause is back-dated to when movement stopped, so the delay is not recorded as time, and
  the fix that resumes the recording is kept as the start of a new segment.

## Not done until

A ride on his phone with the screen off: stop for a minute, see it auto-pause, ride off, see it
resume, and check that the paused stretch is missing from the moving time and that the saved track
has no straight line across the gap.
