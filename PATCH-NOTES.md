# Android patch v2.7 - the start countdown, third piece of issue #24

Code plus docs. The debug APK builds and all 51 app tests pass. Not done until it counts down on the
phone with the screen off.

## What it does

- `start({ countdown: { seconds, cueTemplate, startCue, voice, languageTag } })`. 0 or absent means the
  recording starts at the tap, as it does today; otherwise 3 to 60 seconds, Endurain's range.
- The countdown runs in the recording service, not in the page. That is the whole point: Android
  freezes the WebView within seconds of the app going to the background, which would stall a countdown
  driven by the page. The service is already a location foreground service, so nothing can kill it.
- The GPS runs during the countdown and every fix is dropped. The recording clock starts when the
  countdown ends, so the countdown is never part of the activity and `durationMs` is 0 until then.
- Seconds shown are rounded up: 1 stays on screen until the very end, 0 only once it has passed. The
  snapshot carries `countdownRemainingSeconds` on the same rule, so the page does not need its own timer.
- The last three seconds are spoken once each, then the start cue. The notification says "Starting your
  activity" meanwhile.

## Files

- `StartCountdown.java` (new): the range, the rounding, the cue rule, kept out of the service so it is
  testable without Android.
- `RecordingService.java`: the warm-up state, the drop-everything rule during it, the countdown tick, and
  the recording starting inside the same service when it ends.
- `ActivityRecorderPlugin.java`: reads `countdown` from `start()`.
- `strings.xml`: the countdown notification title.
- `docs/mobile/capability-contract.md`: the countdown contract, and the widened `check()` object.
- `docs/mobile/parity-mobile.md`: E1 now covers the countdown too.

## Tests

51 green: 12 auto-pause, 18 threshold, 8 scheduler, 8 speech, 5 countdown.

## Not done until

A run on his phone: tap start with a 10-second countdown, lock the screen immediately, hear the last
three seconds and the start cue with the screen off, and see the saved activity's duration start from
the end of the countdown rather than the tap.
