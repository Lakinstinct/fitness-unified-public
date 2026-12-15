# Handoff v2.0, supersedes every earlier Android handoff

Unzip at the repo root: replaces mobile/, .github/workflows/android.yml and docs/mobile/.

Commit message:

    android: build lite, plus and pro tiers side by side

    - One matrix job per media tier: lite 180 px from the repository, plus 240 px and pro 360 px
      lifted from openGym's released APKs, each staged and built separately and published as
      fitness-unified-<tier>.apk on a draft release named android-<run>. Draft releases because a
      429 or 749 MB APK does not fit the Actions artifact quota on a free private repo.
    - A pinned debug signing key, committed: Android will not install a build signed with another
      key over an existing one, and CI makes a new debug key every run, so without this each APK
      would need the old one uninstalled first, losing the phone's data.
    - docs/mobile/media-tiers.md now carries the measured sizes, 237, 429 and 749 MB, and states
      that only lite may be handed out until the media licence question is settled.

Verified locally, all three tiers built and measured; lite re-verified at 237 MB and signed with
the committed key, certificate SHA-256 191e6930b6e4474e607ae67d70f45affc93cc089292cc1ba82d97de23e115394.
