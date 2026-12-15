# Notices and attribution

## This project

Fitness Unified is licensed **AGPL-3.0-or-later** (see `LICENSE`), because both
upstreams it merges are AGPL-3.0. If this is ever run as a service that other
people use, the AGPL requires the source of the running version to be offered to
those users. A private repository does not satisfy that requirement; running the
service does.

## Exercise drawings (Everkinetic)

- Source: <https://github.com/everkinetic/data>
- Licence: **CC BY-SA 4.0** (<https://creativecommons.org/licenses/by-sa/4.0/>).
- Used for: the openly licensed exercise picture set in
  `web/public/exercise-media/still/`, staged by
  `scripts/catalogue/stage-open-media.mjs`. `docs/media/README.md` explains why
  this set was chosen and what it does not cover; `docs/media/open-media-map.json`
  maps each staged file back to the Everkinetic exercise it came from.
- Attribution: © Everkinetic, licensed CC BY-SA 4.0. The drawings remain under
  CC BY-SA 4.0 and are not relicensed by this project; a redistribution of them
  must keep this notice and the same licence.

## openGym's Coach module (`coach/`)

- Source: <https://github.com/DuarteSantos8/openGym>, `api/coach/`, at commit
  `1160bc003c7f568482331a089dcba18e6a472036`.
- Licence: AGPL-3.0, the same as this repository.
- Copied unchanged, with two additions of ours: `server.mjs` (the service that
  serves it behind our session) and `PATCHES.md` (why). Running openGym's own
  module is the only way the Coach screens in `web/` are genuinely openGym's.

## openGym

- Source: <https://github.com/DuarteSantos8/openGym>, AGPL-3.0.
- Commit read for the merge: `1160bc003c7f568482331a089dcba18e6a472036`.
- **The exercise media is not AGPL.** The stills and animations in
  `catalogue/media/` are © Aliaksandr Makatserchyk, Gym visual
  (<https://gymvisual.com>). **Permission:** on 16 Dec 2026 openGym's author gave
  permission in writing, in two messages to contact@duarte-santos.ch (relayed by the
  main agent). The first covered the codebase, the animations, the stills, the figure
  illustrations and the app imagery, on one condition: this project is not charged
  for, or charged only nominal fees. The second, asked directly, says the animations
  and stills were purchased with all rights and are unrestricted on his side, so no
  further permission is needed. Attribution is not required by either message; it is
  kept here because it costs nothing. The media are taken from the assets inside his
  released APK, with the release's `.sha256` checked against the download, and are
  fetched at build time rather than committed. The catalogue's text (name, body part,
  equipment, target, description, instructions) is also read from openGym's own files
  at seed time.
- openGym's design system (`frontend/src/index.css`) informed the visual
  language of the web app, as the product owner asked.

## Endurain

- Source: <https://github.com/endurain-project/endurain>, AGPL-3.0.
- Commit read for the merge: `8ababe35321e32f7f9c8d847aec4880db61eec82`.
- **Endurain® is a trademark of João Vitória Silva.** The name and logo are not
  used for this product, in its interface or its repository, and the trademark
  policy (`TRADEMARK.md` upstream) forbids commercial use of them without
  written permission.
- Endurain's documented API contract (client-type header, PKCE exchange, token
  bodies, error URNs, idempotency) is implemented here so that existing clients
  keep working. Its FIT parser's field mapping is reproduced in
  `backend/app/modules/activities/parsers/fit.py`.

## Python and JavaScript dependencies

Every dependency is free and open source, installed from PyPI or npm: FastAPI,
SQLAlchemy, Alembic, psycopg, pydantic, PyJWT, pwdlib (Argon2), fitdecode,
gpxpy, uvicorn; React, Vite, TypeScript. No paid service, API key or card is
needed to build or run this project.
