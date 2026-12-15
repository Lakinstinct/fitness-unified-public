# Android patch v2.3 - recorder pipeline, and auto-pause/announcements corrected to native

Docs only. No code, no build change, no new APK. This includes the v2.2 doc state, so publishing v2.3
alone is enough if v2.2 was missed.

## What changed

- `docs/mobile/decisions.md`: decision 22, the recorder becomes a pipeline of components, with
  auto-pause and voice announcements in the native recorder rather than the SPA. Also carries
  decisions 19-21 from v2.2 (video story is parity; no OCR; camera after parity).
- `docs/mobile/parity-mobile.md`: E1 corrected, and the new section J for the share card.

## Why

He asked us to check FitoTrack (codeberg.org/jannis/FitoTrack, GPL-3.0). It is a native Compose app,
so its screens and Kotlin do not port into our WebView shell, but its recording service is worth
learning from: one position stream with nineteen small components subscribed to it, one concern each.
Our `ActivityRecorder` does three things in one class, which stops working at the fourth.

The correction it forced is the useful part. The checklist said auto-pause and the spoken countdown
were the SPA's job. They cannot be: with the screen off Android freezes the WebView, so its timers and
position callbacks stop, which is the same reason recording itself is native. Both move into the
recorder; openGym already carries the speech half in `SpeechCue`.

Issue #24 carries the detail and the order: auto-pause, then announcements, then barometric elevation
(an improvement, parked if there is no barometer), then steps only if Health Connect proves patchy.

## Files

- `docs/mobile/decisions.md`
- `docs/mobile/parity-mobile.md`
