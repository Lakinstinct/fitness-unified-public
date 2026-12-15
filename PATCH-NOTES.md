# Android patch v2.11 - all six pieces of issue #24 in one drop

This supersedes v2.5 through v2.10. Those were sent one piece at a time; publish **this** one instead,
because the pieces reference each other (the service calls the detector, the scheduler, the barometer
and the step counter) and a partial drop would not compile.

88 app tests green, debug APK builds.

## The six pieces

1. **Auto-pause**, ported from Endurain's `MovementAutoPauseDetector` with its shared vectors. 12 tests.
2. **Spoken announcements**, ported from their threshold calculator, scheduler and speech builder. The
   page sends the localized strings; native only substitutes values. 34 tests.
3. **The start countdown**, in the service rather than the page, because a frozen WebView would stall a
   page-driven countdown. 5 tests.
4. **Power and cadence**, ported from their GATT clients and vectors, in the existing heart-rate plugin
   because they share the scan, the permission and the connection. 22 tests.
5. **Barometric elevation**, ours: pressure to altitude plus a gated climb and descent accumulator. 9 tests.
6. **Steps**, ours from FitoTrack's approach: the counter's difference from a per-recording baseline. 6 tests.

## Files

Main: `AutoPauseDetector`, `GeoDistance`, `AnnouncementThresholds`, `AnnouncementState`,
`AnnouncementSpeech`, `AnnouncementScheduler`, `StartCountdown`, `BleParsers`, `SensorReadings`,
`Barometer`, `StepCounter`, `RecordingService`, `ActivityRecorderPlugin`, `HeartRateSensorPlugin`,
`res/values/strings.xml`, `AndroidManifest.xml` (ACTIVITY_RECOGNITION).

Tests: one file per piece, `app/src/test/java/app/fitnessunified/`.

Docs: `docs/mobile/capability-contract.md` (every new method and field), `docs/mobile/parity-mobile.md`
(E1, E2, E3), `docs/mobile/decisions.md` (decision 22).

## Not done

Nothing here is done by the rule that matters: each piece has to run on his phone with the screen off.
Power and cadence also need sensors on his bike, and the barometer needs a phone that has one.
