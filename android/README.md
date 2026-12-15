# Android shell

This folder is the Capacitor project that turns the web app in `../web` into the
Android app. It is owned by the Android agent; this file records the contract it
builds against so the two sides cannot drift.

## What the shell wraps

- The build output of `../web`: `npm run build` produces `web/dist/`, a static
  bundle with `base: "./"` and hash routing, so it loads from the WebView's
  origin with no server rewrite.
- Point Capacitor's `webDir` at `../web/dist`.

## What the shell must provide to the SPA

- The WebView origin is `https://localhost` (Capacitor 8 on Android). The API
  answers CORS preflights for that origin and for `capacitor://localhost`.
- The SPA resolves its API base at runtime from `localStorage["fu_api_base"]`,
  then `window.__FU_API_BASE__`, then its own origin. The shell should set one of
  those to the server the user paired with, and leave it empty until they pair.
- The SPA detects Capacitor from the user agent and then speaks the mobile auth
  contract (`X-Client-Type: mobile`, PKCE, tokens in the body). No cookie is
  needed on that path. See `../docs/API-CONTRACT.md`.

## What the shell owns

- Secure token storage, the pairing screen, the address the user types in, deep
  links, notifications and any native capability (camera for progress photos,
  keep-awake during a workout, local notifications for the rest timer).
- Anything native that Endurain's own app had is new work: Endurain's Android
  app is a separate Flutter project and nothing from it is inherited here.

## Publishing

The Android agent has no write path to the repository. Hand files or a patch to
the web agent, which commits them on branch `android/v0.1-shell` and reports the
commit SHA back. Nothing merges to the default branch without the owner's word.
