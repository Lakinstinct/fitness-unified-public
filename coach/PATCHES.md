# openGym's Coach service, vendored

This directory is openGym's `api/coach/` copied unchanged from
<https://github.com/DuarteSantos8/openGym> at commit
`1160bc003c7f568482331a089dcba18e6a472036`, except for `server.mjs` and this
note, which are ours.

Why it is copied rather than rewritten: the Coach is 6,345 lines of prompts, a
job queue, payload builders, provider adapters and a validator. Reimplementing it
in Python would be a different coach, not openGym's, and the vendored front end
(`web/`) speaks exactly this protocol. Running openGym's own module, unchanged,
behind our session is the only way the Coach screens are genuinely openGym's.

Licence: AGPL-3.0, the same as this repository. See `NOTICE.md` at the root.

`server.mjs` serves it on its own port. It trusts two headers, `X-FU-User` and
`X-FU-Admin`, and only when `FU_COACH_SECRET` matches: the merged backend is the
only thing that may call it, and it sets those headers after resolving the
session itself. Nothing else is exposed.

The provider is whatever `COACH_*` says: a local Ollama model, or any
OpenAI-compatible endpoint. openGym's own admin screens (`/api/admin/coach/*`)
configure it.
