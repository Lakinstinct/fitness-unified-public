# Android patch v2.6 - spoken announcements, second piece of issue #24

Code plus docs. Ported from Endurain's phone app, tested against their own vectors, debug APK builds.
Not done until it speaks on the phone with the screen off.

## Files

- `AnnouncementThresholds.java` (new): the threshold maths, ported from their
  `AnnouncementThresholdCalculator`. The crossing is interpolated so "every 1 km" is announced at the
  instant the kilometre was crossed, not at the next fix.
- `AnnouncementState.java` (new): the configuration the page sends plus the durable counters that stop
  a milestone repeating, including across a process restart.
- `AnnouncementSpeech.java` (new): the sentence, built by literal substitution into the page's own
  localized templates. Decimal separators follow the locale so German says "1,5 km".
- `AnnouncementScheduler.java` (new): what to speak on a fix and on the clock, with the segment-break
  rule that stops a pause being counted as distance.
- `GeoDistance.java` (new): haversine, shared with the auto-pause detector.
- `RecordingService.java`: parses the configuration, speaks on accepted fixes, ticks once a second so a
  time-based schedule still announces while standing still, and speaks the pause and resume lines.
- `ActivityRecorderPlugin.java`: `start({ announcements })`, `setAnnouncements`, and
  `previewAnnouncement` for the settings screen's sample.
- `docs/mobile/capability-contract.md`: the full configuration shape and what each placeholder means.
- `docs/mobile/parity-mobile.md`: E1 now says what is ported.

## Tests

46 green: 12 auto-pause, 18 announcement-threshold vectors from Endurain's shared file, 8 scheduler
cases, 8 speech cases (substitution, lap vs overall, speed vs pace, no-pace, imperial, German decimal
separator, the clock format, and the preview).

## For the SPA

Announcements need the page to send localized strings, because that is where our translations live:

```
await R.start({ type: 'run', announcements: {
  enabled: true, languageTag: 'en-GB', intervalUnit: 'distance', distanceIntervalMeters: 1000,
  useImperialUnits: false, metric: 'pace',
  distanceUnitTemplate: '{value} km', metricUnitTemplate: '{value} min/km', metricLabel: 'Pace',
  messageTemplate: '{distance} in {duration}, {lapMetric} for the last lap, {overallMetric} overall',
  autoPausedMessage: 'Paused', autoResumedMessage: 'Resumed', noPaceMessage: 'no pace' } })
```

`previewAnnouncement` returns the exact sentence the settings screen should play, so the preview and
the run cannot disagree.

## Not done until

A run on his phone with the screen off and headphones on: the kilometre announcement arrives at the
kilometre, music dips rather than stops, the pause and resume lines fire with auto-pause, and nothing
repeats.
