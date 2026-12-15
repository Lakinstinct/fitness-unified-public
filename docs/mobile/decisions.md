# Decisions, with their reasons

Every call made without asking, in the order they came up. Where a decision could be reversed
cheaply, the reversal is named.

## Stack and shell

1. **Capacitor shell, not Flutter or Kotlin.** openGym's phone app already is its React app in a
   WebView, and its native layer exists. A Flutter or Kotlin app would rebuild 20 native plugins and
   split the UI into two codebases. Cost: Endurain's native-only pieces (GPS recording, BLE) had to
   be written as Capacitor plugins, which is now done.
2. **The shell started from the Capacitor template, then took openGym's code wholesale.** The
   template proved the build chain in an hour; then all 54 of openGym's classes, its resources and
   its manifest were ported in, package renamed. The result is openGym's Android app under our
   applicationId.
3. **One Android project, in `mobile/`.** The web app keeps no `android/` folder of its own: there is
   exactly one place a phone build comes from.

## Distribution and licensing

4. **Sideload only, no Play Store.** No developer fee, and openGym's store exception covers only
   builds it publishes itself, so a Play listing of this fork would be a licence problem. The app
   updates itself from a downloaded APK instead.
5. **The updater refuses an APK that is not this package.** openGym's updater installs whatever it is
   handed; ours reads the package name inside the download and refuses anything that is not
   `app.fitnessunified`, so a wrong update URL cannot put a second, unrelated app on his phone.
6. **Exercise media: three tiers, all distributable.** openGym's author gave written permission
   (16 Dec 2026) to use his animations, stills, illustrations and app imagery, with no requirement to
   keep the credit, asking only that the app is not sold. Asked again specifically about the Gym
   visual media, he confirmed the grant covers it and that no further permission is needed. So lite
   (180 px), plus (240 px) and pro (360 px) may all be built and handed out. We keep the credit and the
   notice anyway. The build stages whichever tier `MEDIA_DIR` names, and the 180 px set from the
   repository at pinned commit 1160bc0 is the default. Files are never extracted from an App Store
   build, whose higher sets are in-app purchases: they come from the author.
7. **The launcher icon is our own mark**, a barbell drawn as plain rectangles and generated at every
   density for every icon variant. openGym's logo is theirs. See `substitutions.md` 5.
8. **AGPL stays.** The merged source is AGPL-3.0 and the notice ships with the app. A source link
   inside the app is still owed (item G1).

18. **A pinned debug signing key is committed** (`mobile/android/keystore/debug.keystore`, alias and
    password `fitnessunified`). Android refuses to install a build signed with a different key over
    an existing one, and CI generates a fresh debug key every run, so without this each new APK would
    have needed the old one uninstalled first, taking the phone's data with it. Its SHA-256
    fingerprint is `191e6930b6e4474e607ae67d70f45affc93cc089292cc1ba82d97de23e115394`, which is what
    a future `assetlinks.json` would name for native passkeys. It is a debug key for a personal app;
    a store build would need a release key the owner holds.

## Data and privacy

9. **Tokens live only in the Android Keystore** (`@aparajita/capacitor-secure-storage`), never in a
   file and never in localStorage, so nothing rides out in a Google backup.
10. **Backup rules exclude the media folders from cloud backup** (a whole backup is dropped past
    25 MB) but keep them for device transfer, and exclude every file that could hold a session,
    including openGym's own `opengym-remote.json`, kept as defence in depth.
11. **Recording data never leaves the phone by itself.** The GPS track is written to the app's own
    storage as it arrives, and only the page uploads it.

## Scope, and what replaced what was blocked

12. **Wear OS: parked, and Health Connect covers the data.** No watch to test on, and a second APK to
    distribute. Health Connect already carries a watch's data to the phone. See `substitutions.md` 1.
13. **Garmin watch app: parked.** openGym's Connect IQ listing is theirs and a fork would need its own
    developer account and review. Reversal: port `src/ciq` and Garmin's SDK, about a day, if a Garmin
    watch ever appears.
14. **Garmin data: in scope through Garmin Connect on the backend side, and it needs no developer
    programme.** Endurain's module signs in to his own Garmin Connect account with the MIT-licensed
    `garminconnect` client, MFA included. An earlier note of mine said a developer account was
    required; reading the module settled that, and it is not.
15. **Deep links: our own free scheme, `fitnessunified://`.** No domain needed. openGym's
    `opengym.ch` and `opengym://` filters were removed because they are theirs. https App Links stay
    out of scope until a domain exists.
16. **Two API namespaces are deliberate.** `/api` is the compatibility layer the vendored openGym
    front end speaks; `/api/v1` is the merged API for new screens.
17. **Cardio recording is native, GPX is not.** The GPS track and the heart rate are taken natively
    (`ActivityRecorder`, `HeartRateSensor`), because a WebView stops receiving positions when Android
    freezes it. Building GPX and uploading it is the SPA's job, which keeps the file format and the
    retry policy in one place.

## Share card (his order, 16 Dec 2026)

19. **FitShare parity first, exactly what it has, and the video story is part of it.** He asked for
    FitShare's feature set before anything of our own. Two formats come out of it, the transparent
    PNG card and the 1080x1920 video story, and both are parity. The video story is sequenced after
    the image card because it needs one new native plugin, not because it is optional: FitShare
    writes the MP4 by compositing the card over a picked video clip with AndroidX Media3 Transformer
    (`VideoExporter.kt`, silent by default, `setRemoveAudio(!keepSound)`), so ours does the same and
    the overlay is the very PNG the image card already produces. Reversal if the plugin turns out
    worse than expected: the card alone still works and video waits, but it stays owed.
20. **No OCR, because our app holds the numbers.** FitShare reads workouts out of other apps'
    screenshots because it has no data of its own. The merged app knows the distance, time and heart
    rate of its own workouts, so the card is built from real numbers. Importing a screenshot from Mi
    Fitness or Garmin stays an optional extra, never a dependency.
21. **Camera comes after parity, and it is small.** Not in the parity build (#21). When it comes, the
    preview is `getUserMedia`, which openGym's own progress-photo camera already proves inside this
    WebView, and capture is one `drawImage` of the video element into the card canvas.

## Recording pipeline (checked against both upstreams, 16 Dec 2026)

22. **Auto-pause, announcements, the start countdown and BLE power/cadence are ports from Endurain, not
    new designs, and they belong in the native recorder.** He asked us to check Endurain's own phone app
    before building any of it, and it already has all four: `MovementAutoPauseDetector` with a
    configurable delay (5 s default) and shared vectors, `AnnouncementThresholdCalculator` with
    `AnnouncementScheduler`, `AnnouncementSpeechBuilder` and a `TextToSpeech` announcer that ducks other
    audio, a native start countdown with a wake lock, and GATT clients for 0x180D, 0x1818, 0x1816 and
    0x1814 with shared vectors. All AGPL-3.0, our own licence, so the Kotlin ports directly; what we
    write is the Capacitor plumbing and the SPA settings screens. This corrects the first version of this
    entry, which credited FitoTrack for the auto-pause and announcement design: FitoTrack contributes only
    what Endurain lacks, barometric elevation and step counting, and its component-pipeline recorder shape
    is still the model for our one-class `ActivityRecorder`. The planning correction it forced: the parity
    checklist called auto-pause and the spoken countdown "the SPA's", and they cannot be, because Android
    freezes the WebView with the screen off, so its timers and position callbacks stop, the same reason as
    decision 17. See #24.
