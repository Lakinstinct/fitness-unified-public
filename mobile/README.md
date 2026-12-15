# Android shell

The merged openGym + Endurain app for Android. A Capacitor 8 WebView shell around the
merged web app in `../web`, with native capability added as Capacitor plugins.

- `www/` is generated: `node scripts/copy-web.mjs` copies the web build in, or leaves the
  placeholder page when there is no build yet. Do not edit `www/` by hand.
- `android/` is the Gradle project. `applicationId app.fitnessunified`, minSdk 24,
  compileSdk and targetSdk 36.
- Build: `npm ci && node scripts/copy-web.mjs && npx cap sync android && (cd android && ./gradlew assembleDebug)`.
  CI does the same thing in `.github/workflows/android.yml` and uploads the APK.
- The app runs at `https://localhost` inside the WebView, which is a secure context, so
  WebCrypto (needed for the PKCE verifier) works. Passkeys do not: the app signs in with the
  server's mobile PKCE flow instead.
- Native pieces ported from openGym's `frontend/android` project arrive as plugins, one per
  feature, not as a wholesale copy. Nothing is ported yet.

## Three tiers

CI builds the app three times, once per media tier: `lite` (180 px, the repository's set),
`plus` (240 px animations lifted from openGym's Plus APK) and `pro` (360 px from their HD APK).
Each lands on a draft release named `android-<run>` as `fitness-unified-<tier>.apk`, because a
429 MB or 749 MB APK does not fit the Actions artifact quota on a free private repo. Measured sizes:
237 MB, 429 MB and 749 MB. All three may be handed out: openGym's author granted use of the media in
writing, Gym visual's animations included. See `docs/mobile/media-tiers.md`.

## Building on a small machine

A 2 GB box OOMs with the default JVM settings and the Kotlin compile daemon. Build like this:

    ./gradlew assembleDebug --console=plain -Dkotlin.compiler.execution.strategy=in-process

with `org.gradle.jvmargs=-Xmx640m`, `org.gradle.daemon=false`, `org.gradle.parallel=false` and
`org.gradle.workers.max=1` in `android/gradle.properties`, and no other JVM running. CI has 7 GB
and needs none of this.

## Exercise media

The app stages openGym's exercise stills and animations into the build with
`scripts/catalogue/stage-media.mjs`. The 180 px set from openGym's repository is the default.

Higher tiers (240, 360, 480, 720, 1080 px) may also ship: openGym's author has given written
permission to use his animations, stills, illustrations and app imagery, asking only that the app is
not sold and that credit stays. We keep the credit and the notice anyway. To build a higher tier, set
the repository variable `MEDIA_DIR` to a folder of that media (with `still/` and `clip/`) and
`MEDIA_CLIP_EXT` to `webp` for the animated-WebP sets; the workflow then stages that instead of the
180 px default. The files are not committed, because a tier is hundreds of megabytes.

## Three tiers

CI builds the app three times, once per media tier: `lite` (180 px, the repository's set),
`plus` (240 px animations lifted from openGym's Plus APK) and `pro` (360 px from their HD APK).
Each lands on a draft release named `android-<run>` as `fitness-unified-<tier>.apk`, because a
429 MB or 749 MB APK does not fit the Actions artifact quota on a free private repo. Measured sizes:
237 MB, 429 MB and 749 MB. All three may be handed out: openGym's author granted use of the media in
writing, Gym visual's animations included. See `docs/mobile/media-tiers.md`.

## Building on a small machine

A 2 GB box OOMs with the default JVM settings and the Kotlin compile daemon. Build like this:

    ./gradlew assembleDebug --console=plain -Dkotlin.compiler.execution.strategy=in-process

with `org.gradle.jvmargs=-Xmx640m`, `org.gradle.daemon=false`, `org.gradle.parallel=false` and
`org.gradle.workers.max=1` in `android/gradle.properties`, and no other JVM running. CI has 7 GB and
needs none of this.
