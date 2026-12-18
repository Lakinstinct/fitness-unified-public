# Changelog

What changed, newest first. The README is the showcase; this file is the record.

Before 18 December 2026 the work happened in the private upstream repository, so only the
results are listed here. Feature-level status for every area lives in
[docs/PARITY.md](docs/PARITY.md), which is the place to look for what is done, partial or
not started.

## android-18 · 18 December 2026

First release published on this repository.

- **Android, pro tier.** `fitness-unified-pro.apk`, 785,367,494 bytes (749 MiB), built by the
  `android-debug` workflow from `7dce5db`. Debug-signed, sideload only, and it will not
  update over a release-signed install of the same app.
- **A download button in the README**, pointing at that APK on this repository's own
  release instead of a private one.
- **This repository mirrors the private source** so the checks and the APK build can run
  here.

## 16 December 2026

- **Exercise media cleared in writing.** openGym's author gave permission, in two messages,
  for the Gym visual stills and animations to be redistributed, including the plus and pro
  tiers, and confirmed no further permission is needed. Recorded in
  [NOTICE.md](NOTICE.md) and [docs/mobile/media-tiers.md](docs/mobile/media-tiers.md).
- **Sharing with a trainer, read side.** Codes hashed and single-use, per-category scopes, a
  versioned consent record, the member's log and export, and pausing when the trainer role
  goes; `GET /api/trainer/members` and `/member` project the member's document through the
  grant, category by category, checked against upstream's own projections.
- **The trainer flag** the app reads, so the screens appear only once they work.
- **Account and admin routes**, the cardio recorder, the phone's server sign-in, the openly
  licensed exercise picture set, and a Garmin Connect import command.

## Older than this file

Entries before 16 December 2026 live in the private upstream repository's history. Nothing
in that history is summarised here rather than described, and nothing is claimed as working
that [docs/PARITY.md](docs/PARITY.md) does not call done.
