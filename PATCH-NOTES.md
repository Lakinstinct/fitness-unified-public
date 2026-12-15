# Handoff v0.1.2, applies on top of android/v0.1-shell

Commit message:

    android: build the phone flavour in CI and keep server tokens out of backups

    - CI now builds the SPA with VITE_MOBILE=1 instead of `npm run build`. The plain build ships the
      web shell: web/src/main.jsx registers the service worker only when !MOBILE, and openGym's
      check-mobile-bundle.mjs exists to catch a web build inside an APK. Exercise media is staged
      into dist/ the same way openGym's build:mobile does.
    - Backup rules exclude opengym-remote.json (openGym's server token) and the Health Connect
      cache from cloud backup and device transfer. Without this a token could ride along in a
      Google backup of the app.
    - docs/mobile/capability-contract.md names the storage files the Android side depends on.

Unzip at the repo root. Contains only the files that changed since v0.1.1.
