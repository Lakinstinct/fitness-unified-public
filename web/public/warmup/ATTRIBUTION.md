# Attribution and licence

All eight animations are by **Dinh Bui Xuan** (LottieFiles profile: https://lottiefiles.com/buixuandinh).

Every file page carries the same licence line, read from the page itself on 16 Dec 2026:

> **Free to use under the Lottie Simple License**

Licence text: https://lottiefiles.com/page/license ("Lottie Simple License (FL 9.13.21)").
What it allows, read from that page: download, reproduce, modify, publish, distribute and publicly display the files, **including for commercial purposes**; **attribution is not required** ("Use of Files without attributing the creator(s) of the Files is permitted under this license, though attribution is strongly encouraged"); anything redistributed must carry the same terms, and the files may not be compiled to build a similar or competing service.

| # | File | Source page | Original file |
|---|------|-------------|---------------|
| 1 | walking-hip-opener.json | https://lottiefiles.com/free-animation/walking-hip-opener-standard-yJtiYrJwk0 | https://assets-v2.lottiefiles.com/a/e3bb3a29-dd13-4ddd-b090-9c432fe14266/yJtiYrJwk0.lottie |
| 2 | jumping-jack.json | https://lottiefiles.com/free-animation/jumping-jack-Q3NN7cRkd4 | https://assets-v2.lottiefiles.com/a/8c2969a2-116a-11ee-ae24-8ba0ad01121d/PL84M8aMWv.lottie |
| 3 | squat-reach.json | https://lottiefiles.com/free-animation/squat-reach-Dp1w6IjOlQ | https://assets-v2.lottiefiles.com/a/bf1f7a6c-1175-11ee-ae9f-2359fb1b49ba/NZQJOYnhVs.lottie |
| 4 | lunge.json | https://lottiefiles.com/free-animation/lunge-Ls3pMlE0a0 | https://assets-v2.lottiefiles.com/a/8c3bfbda-116a-11ee-ae27-27c841c68b90/3wj4p7PlV4.lottie |
| 5 | shoulder-stretch.json | https://lottiefiles.com/free-animation/shoulder-stretch-EN29iDeQQg | https://assets-v2.lottiefiles.com/a/2de7198a-116e-11ee-9559-473e83062dcb/sJ3OWqDNoL.lottie |
| 6 | inchworm.json | https://lottiefiles.com/free-animation/inchworm-oMKbWGAaDD | https://assets-v2.lottiefiles.com/a/8c27d682-116a-11ee-ae23-838ae461b028/yXjVtxnIso.lottie |
| 7 | cobra-stretch.json | https://lottiefiles.com/free-animation/cobras-w0bL4N81bN | https://assets-v2.lottiefiles.com/a/21be1e42-1173-11ee-83c0-4322d3669e57/hSoYnF3LmV.lottie |
| 8 | forearm-stretch.json | https://lottiefiles.com/free-animation/forearm-stretch-exercise-for-tired-of-cancer-bv-JPM0xvI0po | https://assets-v2.lottiefiles.com/a/b96dac7e-1189-11ee-814c-77fd8d07983b/wsuy6czYqi.lottie |

## What was changed in each file

These are the plain Lottie JSON files taken out of each dotLottie package, with two edits. The Lottie Simple License treats modifications as derivative works that must be distributed under the same terms, which an app bundling them does.

1. **Raster assets inlined** (`assets[].p` becomes a `data:image/png;base64,` URI). Two files carry one image each; inlining makes every JSON self-contained, so there are no side files to serve and nothing to 404.
2. **Baked background removed** (6 files). The artwork shipped with an opaque `#f5f5f5` rectangle named "White Solid 1" (or "Pale Red Solid 48" in lunge) covering the whole canvas. Its opacity is set to 0, so the figure sits on the app surface instead of showing as a pale square. Files affected: jumping-jack, squat-reach, lunge, shoulder-stretch, inchworm, cobra-stretch. `walking-hip-opener` and `forearm-stretch` never had one.

## Embedded raster assets — true resolution

| File | Asset | Pixels | Bytes | Drawn size in artboard |
|------|-------|--------|-------|------------------------|
| jumping-jack | images/image_0.png | **32 × 50** | 1,882 | 32 × 50 at 100% scale in a 720 artboard |
| shoulder-stretch | images/image_0.png | **100 × 49** | 3,051 | 100 × 49 at 100% scale in a 720 artboard |

Each file contains exactly one image asset, and that is the largest version embedded in it — there is no higher-resolution copy inside the download. Both are small detail elements drawn at 1:1 in the artboard (about 4% and 14% of the frame width), not the figure, so they do not soften the illustration. The PNGs are also kept loose in `assets/img/` for inspection.

## Artboards

- 1080 × 1080: walking-hip-opener, forearm-stretch.
- 720 × 720: jumping-jack, squat-reach, lunge, shoulder-stretch, inchworm, cobra-stretch.

Only those two exist at 1080; the profile publishes one file per exercise, so there is no 1080 version of the other six to fetch. Nothing was upscaled.
