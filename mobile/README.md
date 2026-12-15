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
