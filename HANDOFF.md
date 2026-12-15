# Handoff: android/v0.1-shell

Files for the web agent to commit on branch `android/v0.1-shell` (do not touch `main`).

## Commit message

    android: add the Capacitor shell, CI build and mobile parity docs

    Shell project at mobile/ (Capacitor 8, applicationId app.fitnessunified, minSdk 24,
    compile/target 36) that wraps the web app's static build: scripts/copy-web.mjs copies
    web/dist into www/, or keeps a placeholder page when there is no build yet.

    CI in .github/workflows/android.yml builds web/ then the shell and uploads a debug APK.
    Verified locally: assembleDebug produces a 4.2 MB debug APK.

    Docs: docs/mobile/shell-decision.md (why Capacitor, auth, offline model, licensing),
    docs/mobile/parity-mobile.md (mobile checklist, openGym design rule),
    docs/mobile/api-contract-needs.md (what the backend must expose for the app).

## Layout expected in the repo

    .github/workflows/android.yml
    mobile/                 the shell (this handoff)
    mobile/www/             generated, placeholder until web/dist exists
    web/                    the merged SPA (yours); mobile reads web/dist
    docs/mobile/*.md

If your SPA lives somewhere other than web/, set WEB_DIST=<path to the dist> for
scripts/copy-web.mjs, or tell me the path and I will change the default.

## What the shell needs from the SPA build

1. A relative base (`base: './'`) so assets load inside the app.
2. Routing that needs no server rewrite (hash router, or an in-app fallback).
3. One API client module with a runtime-configurable base URL.
4. No httpOnly-cookie dependence on the mobile path; mobile auth is the server's PKCE flow
   (docs/mobile/api-contract-needs.md).
5. CORS for the Capacitor origin `https://localhost`.
