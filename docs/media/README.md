# Exercise media: what ships, what cannot, and what replaced it

His instruction (16 Dec 2026): where something is blocked on a paid account, a
licence or hardware, do not park it as out of scope. Find an open or free
replacement, use it, record its licence and attribution, and say in writing what
it does not cover.

This is the first case that instruction applied to.

## What was blocked

openGym's exercise stills and animations (`catalogue/media/`) are © Aliaksandr
Makatserchyk, Gym visual. Its `NOTICE.md` says they are for use inside openGym
only, that a third party may not reuse or integrate them, and that anyone
wanting them for their own software must license them from gymvisual.com. That is
a paid licence, and it is not one this project can hold.

What its notice *does* allow: "A non-commercial fork of openGym may keep the
unmodified 180 px media together with this notice." The Android build uses that
allowance, and only that: the CI workflow fetches the 180 px set at build time
and never commits it (`.github/workflows/android.yml`, step "Fetch the 180 px
exercise media"). So his own phone gets pictures for the whole catalogue, legally,
and the repository redistributes none of them.

## What replaced them

**Everkinetic** — <https://github.com/everkinetic/data> — **CC BY-SA 4.0**.

- 293 exercises, two drawings each (start and end position) of a human figure
  performing the movement, plus a name, primer, equipment, primary and secondary
  muscles and written steps.
- 140 of them matched a catalogue exercise by name and are staged as
  `web/public/exercise-media/still/<img>.webp`, at 480 px, by
  `scripts/catalogue/stage-open-media.mjs`. `docs/media/open-media-map.json`
  records which file came from which Everkinetic exercise.
- The files sit under the same names the app already asks for
  (`exercise-media/still/<img>.webp`), so nothing in the front end changed: a
  catalogue exercise whose own file is not shipped now shows an Everkinetic
  drawing instead of an empty frame, and the fetched 180 px file wins wherever it
  exists.
- Attribution, which CC BY-SA 4.0 requires, is in `NOTICE.md`, in
  `open-media-map.json` per file, and on the app's licence screen.

**What it does not cover.** 140 of the catalogue's 5,632 exercises have a picture
from this set. It is not a drop-in replacement: the drawings are line art of a
figure, not photographs of the movement on equipment, and there are no
animations. An exercise outside the 140 shows the app's normal empty frame unless
the 180 px set is present. That is the honest state of it, and this note is here
so nobody later assumes the catalogue is fully illustrated.

## What else was tried, and why each was refused

| Set | Licence as published | Why not used |
|---|---|---|
| Gym visual via `hasaneyldrm/exercises-dataset` (1,324 exercises, animated GIFs, 180 px) | Media © Gym visual, redistributed there under *their own* written permission; the README says cloning that repository grants no rights | Needs a licence from Gym visual. Best coverage by far; not ours to ship. |
| `yuhonas/free-exercise-db` (800+ exercises, two photos each) | Data Unlicense; **images** explicitly "do not assume they are public domain" | The JSON is usable, the pictures are not clearly licensed. |
| wger's exercise images | wger is AGPL-3.0; its images are mostly the Everkinetic set with their own attribution | Same pictures as Everkinetic, one remove further from the source. Using Everkinetic directly keeps the attribution exact. |
| Everkinetic's own image host (`img.everkinetic.com`) | CC BY-SA 4.0 | The domain no longer resolves. The drawings are still in the repository under `dist/png`, which is where the script fetches them. |
| Wikimedia Commons exercise photographs | Mostly CC BY-SA, but scattered, inconsistent framing, no exercise vocabulary | Nothing to match a catalogue against. |

## Reproducing it

```bash
node scripts/catalogue/stage-open-media.mjs --dry-run   # what would match
node scripts/catalogue/stage-open-media.mjs             # write the files
```

Needs ImageMagick (`magick`) for the WebP conversion. Existing files are never
overwritten, so it is safe to run after the 180 px fetch.
