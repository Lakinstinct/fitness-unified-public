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

## Building on a small machine

A 2 GB box OOMs with the default JVM settings and the Kotlin compile daemon. Build like this:

    ./gradlew assembleDebug --console=plain -Dkotlin.compiler.execution.strategy=in-process

with `org.gradle.jvmargs=-Xmx640m`, `org.gradle.daemon=false`, `org.gradle.parallel=false` and
`org.gradle.workers.max=1` in `android/gradle.properties`, and no other JVM running. CI has 7 GB
and needs none of this.

## Exercise media: 180 px, on purpose

The app ships openGym's exercise stills and animations at **180x180 px**, staged into the build by
`scripts/catalogue/stage-media.mjs`, and that is a licensing limit, not an oversight. Gym visual
licensed the media to openGym only. openGym's NOTICE.md allows a non-commercial fork to keep the
unmodified 180 px media with the notice; the larger 240 px and 360 px sets exist only inside
openGym's own app packages and may not be extracted or reused. Do not "fix" the resolution by
finding bigger files: HD needs a licence from gymvisual.com, and until there is one the 180 px set
and the notice travel together. The notice is copied next to the media in the build
(`exercise-media/NOTICE.md`).
