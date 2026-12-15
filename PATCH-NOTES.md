# Handoff v0.4, applies on top of android/v0.1-shell after v0.3

Commit message:

    android: fetch the 180 px exercise media at a pinned upstream commit

    The repository carries no catalogue/ and no scripts/catalogue/, so the media staging step
    silently did nothing and the APK would have shipped without a single exercise image. CI now
    fetches openGym at a pinned commit (1160bc0, v1.4.7) and stages its 180 px media, unless the
    repository already has it. Pinned so an upstream change cannot alter what we ship, and kept
    out of git so a clone does not drag 216 MB.
