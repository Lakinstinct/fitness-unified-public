# The permissions page, parked as an idea

**What it was.** One page listing every permission this build declares: grouped, each with a plain
English reason, whether it is needed or optional, what breaks if you refuse it, and which feature it
buys. Generated from the built Android manifest, so it could not drift. `preview.png` is what it
looked like rendered from the real component.

**Why it is here and not in the app.** On 18 Dec 2026 he chose openGym's way instead: one screen per
permission at first start, one Continue each, nothing listed up front. The page had been built first,
because that was the earlier ask (disclose everything, in the repo, the app, the web app, the API and
the docs). It is kept rather than deleted, so the work is readable instead of sitting in a branch
nobody remembers. The decision is his: Telegram message 168210874, 08:12 IST.

**What still ships from that work.** Only the screen itself is parked. Everything it rendered from is
live, and the first-start screens read the same file:

| Piece | Where |
| --- | --- |
| The generated list, 42 permissions | `web/src/permissions.generated.json` |
| The repository copy people read | `docs/PERMISSIONS.md` |
| The API | `GET /api/v1/permissions`, `backend/app/modules/permissions/` |
| The API docs section | `docs/API-CONTRACT.md`, between the generated markers |
| The build check that fails on drift | `.github/workflows/android.yml` |
| The generator and the reasons | `mobile/permissions/` |

So the record exists in four places without the page. What the app no longer has is a screen where a
person can read the whole list at once; the first-start screens say what each ask buys, one at a time.

**Bringing it back** is the screen and its two doors, nothing else:

1. Move `Permissions.jsx` back to `web/src/views/`.
2. In `web/src/App.jsx`: import it, and put it ahead of both gates, as
   `const view = l => (l.pathname === '/permissions' ? <Permissions /> : !authed ? <Login /> : …)`, with
   the boot-screen condition also letting `/permissions` through. Commit `dfa1d4e` on
   `feat/permission-disclosure` has the exact code.
3. A row in Settings → About & updates, and a Permissions button on the sign-in screen, so it is
   reachable without an account.
4. Move `Permissions.test.jsx` back to `web/src/views/` beside it.

**Why the test does not run here.** Vitest's root is `web/`, so a test under `docs/` is never
collected: a parked idea cannot fail the build. It imports the component and the generated file by
relative path, so it runs again the moment it is moved back.

**Files.** `Permissions.jsx` (the screen), `Permissions.test.jsx` (its three tests), `preview.png`
(rendered at 1280 px wide from the built app).
