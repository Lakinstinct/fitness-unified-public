# Android patch v2.2 - share-card scope corrected, video story recorded as parity

Docs only. No code, no build change, no new APK.

## What changed

- `docs/mobile/decisions.md`: three new decisions (19-21). The video story is part of FitShare parity
  and is sequenced second only because it needs a native plugin; no OCR because our app holds the
  workout's own numbers; the camera comes after parity.
- `docs/mobile/parity-mobile.md`: new section J, the share card. J1 image card, J2 video story (parity,
  second), J3 camera (after parity, not part of it).

## Why

His order was FitShare parity first, exactly what FitShare has. An earlier version of the Android
issues treated the video story as something optional to consider later. It is not: FitShare exports a
1080x1920 MP4 story and so must we. The issues are corrected (#18 comment, #19 comment) and the video
story now has its own issue, #22, which carries the plugin design.

Reading FitShare's exporter also made the work smaller than we had estimated. The video story is not
an animated card: the background is a picked clip and the card is a static transparent overlay
composited over it, which FitShare does with AndroidX Media3 Transformer in a single call. So the
native half is one Capacitor plugin and a Gradle dependency (Apache-2.0), not a hand-written encoder.

## Files

- `docs/mobile/decisions.md`
- `docs/mobile/parity-mobile.md`
