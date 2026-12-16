# What is actually inside openGym's released APKs

Measured on 16 Dec 2026 from the v1.4.7 GitHub release assets, not from their docs. All three tiers
may be built and handed out: see the grant below.

## The three tiers that exist

| Release asset | APK | Animations | Animation size in APK | Stills |
|---|---|---|---|---|
| `openGym-1.4.7.apk` (Standard) | 323 MB | 6,554 at **180x180** | 256 MB | 6,554 at 180x180, 35 MB |
| `openGym-Plus-1.4.7.apk` (Plus) | 433 MB | 6,554 at **240x240** | 366 MB | 6,554 at 180x180, 35 MB |
| `openGym-HD-1.4.7.apk` (HD) | 768 MB | 6,554 at **360x360** | 701 MB | 6,554 at 180x180, 35 MB |

There are no 480, 720 or 1080 builds in the Android release. Three tiers is all that exists there.

## Format and naming

- Animations are **animated WebP** in every tier (VP8X container with an ANIM chunk), not MP4. The
  repository's own 180 px set is MP4, which is why the two are not interchangeable without the
  build flag.
- Names are the exercise ids, the same numbering the catalogue uses:
  `assets/public/exercise-media/clip/<id>.webp` and `.../still/<id>.webp`, from `0001` upwards,
  6,554 of each. No mapping is needed.
- The SPA already supports this: `VITE_CLIP_EXT=webp` makes it show animated WebP instead of MP4,
  and the staging script sets that when it is given a WebP folder.

## What each choice would make our APK

Our build without media measured **46.7 MB** on 16 Dec 2026 (`fitness-unified-0.1.0-v2.11-slim-debug.apk`,
46,738,462 bytes): 20.4 MB of ML Kit barcode native libraries, 16.5 MB of the SPA's translation
bundles, 7.9 MB of code. An earlier note here said 21 MB; that was before the barcode scanner and
the locale bundles were in the build, and it is corrected here. Adding a tier as-is:

| Tier | Media | Our APK, built and measured | Free space needed to install |
|---|---|---|---|
| **lite** | 180 px MP4 from the repository | **237 MB** | about 500 MB |
| **plus** | 240 px animated WebP from their Plus APK | **429 MB** | about 900 MB |
| **pro** | 360 px animated WebP from their HD APK | **749 MB** | about 1.6 GB |
| (not a tier) | 180 px animated WebP from their Standard APK | about 312 MB, computed | about 650 MB |

All three were built here, not estimated. lite is smaller than their own Standard because the
repository's MP4 animations compress better than the animated WebP set.

## The honest limits

- **Stills do not get sharper in any tier.** All three builds carry the same 180x180 stills, 35 MB.
  Only the animations scale. If he is looking at a still image and finding it soft, no tier fixes it.
- **HD is 757 MB.** It installs, but it needs about 1.6 GB free during install and the first launch
  takes longer. Plus is the sensible phone choice: sharp on a 1080p screen at about half HD's size.
- **Distribution: settled in writing.** The APK's own notice says the animations are Gym visual's and
  that third parties may not redistribute them, which is why the question was asked rather than
  assumed. openGym's author answered on 16 Dec 2026: "Yes, my go-ahead covers the Gym Visuals
  animations and stills as well. Those visuals were purchased with all rights and credits to
  reproduce and use them for a good cause with no restrictions from Gym Visuals... You do not need
  any further permission from me for anything." That is the source for every tier shipping.
- **Getting the files means downloading their APK.** For Plus that is a 433 MB download, then the
  media is lifted out of it. Two ways to do it, and the second is better:
  1. In CI, per build: download the release asset and extract. Adds a 433 MB download and a minute
     or two to every build.
  2. Once, here: extract the tier and attach the media as a release asset in our own repository, so
     CI downloads only the media and never their APK. Cheaper and repeatable, but it needs a release
     created in the repo.
