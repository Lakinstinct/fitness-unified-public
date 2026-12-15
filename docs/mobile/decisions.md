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
6. **Exercise media: openGym's 180 px set, fetched at a pinned commit.** The larger 240/360 px
   sets exist only inside openGym's packages and are not extracted from them. Pinned to commit
   1160bc0 so an upstream change cannot alter what he installs.
   **Permission (16 Dec 2026):** openGym's author gave permission in writing, by e-mail from
   contact@duarte-santos.ch, relayed by the main agent, for this project to use the codebase,
   the animations, the exercise stills, the figure illustrations and the app imagery, on the
   one condition that it is not charged for, or charged only nominal fees. Keeping the credit
   and licence terms is not required; credit is kept anyway. So the 180 px set is used under
   that grant, not only under the notice's non-commercial fork allowance, and the licence
   question on the media is closed. The condition is the one to keep: this build stays free or
   nominal. Higher-resolution sets are still not taken out of a package; they are asked for.
7. **The launcher icon is our own mark**, a barbell drawn as plain rectangles and generated at every
   density for every icon variant. openGym's logo is theirs. See `substitutions.md` 5.
8. **AGPL stays.** The merged source is AGPL-3.0 and the notice ships with the app. A source link
   inside the app is still owed (item G1).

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
