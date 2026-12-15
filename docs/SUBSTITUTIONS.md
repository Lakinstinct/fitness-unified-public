# Substitutions: what was blocked, what replaced it, what it does not cover

His instruction (16 Dec 2026): where a paid account, a licence or hardware blocks
an item, do not park it as out of scope. Find an open or free replacement, use
it, record its licence and attribution, and write down what the replacement does
not cover, so nobody later assumes full parity where there is a substitute.

Each entry: what was blocked, what is used instead, its licence, why it is the
best available, and the gap that remains.

## Exercise pictures

> **Update, 16 Dec 2026: the restriction below is lifted, and it covers the
> animations too.** openGym's author said so in writing, in a second message to the
> same address (contact@duarte-santos.ch, relayed here by the main agent): the
> exercise animations and stills were purchased with all rights and are unrestricted
> on his side, and no further permission is needed. That settles the one question
> this document raised - whether he could grant what is licensed to him from Gym
> visual - in our favour, in his words. Earlier he had granted the codebase, the
> animations, the stills, the figure illustrations and the app imagery on one
> condition: this project is not charged for, or charged only nominal fees. Keeping
> the credit and licence terms is not required; credit is kept anyway (NOTICE.md and
> the About page), because attribution costs nothing and the author did the work.
> The condition is the part to honour: this build stays free or nominal. The media
> come from the assets inside his GitHub release APK, not from a Play-signed build,
> and the release's own `.sha256` file is checked against the download.

- **Blocked (before the grant above):** openGym's stills and animations are
  © Gym visual, licensed for use inside openGym only. Reusing them needed a
  licence from gymvisual.com.
- **Used instead:** Everkinetic drawings, <https://github.com/everkinetic/data>,
  **CC BY-SA 4.0**. 140 catalogue exercises staged at 480 px by
  `scripts/catalogue/stage-open-media.mjs`.
- **Why:** the only openly licensed illustration set with a real exercise
  vocabulary and a live source. Gym visual's own sets need a paid licence;
  free-exercise-db's images are not clearly licensed; wger's are the same
  Everkinetic drawings one step removed; Everkinetic's image host is gone but its
  repository still carries the files.
- **Gap:** 140 of 5,632 exercises, line art rather than photographs, no
  animations. His own phone keeps the full 180 px set through the build-time fetch.
  With the grant above, the fetched set is used under the author's permission (free
  or nominal fees) rather than only under the notice's non-commercial fork
  allowance, and the licence-terms requirement no longer applies. The fetch is
  still pinned to one upstream commit, so what ships cannot change under us.
  Since the second message, the higher tiers are available on the same terms: the
  240 px (Plus) and 360 px (HD) animation sets are in his released APKs and are
  covered by the same grant, which is why the Android build can now offer a tier.
- Full reasoning: `docs/media/README.md`.

## Garmin

- **Blocked:** Garmin's official Health API needs partner approval, which is an
  account this project cannot create.
- **Used instead:** the user's own Garmin Connect account through
  `garminconnect` (**MIT**), the same client Endurain uses, MFA included. No
  developer programme, no fee.
- **Why:** it reads the real account, so a watch and a bike computer both arrive
  with the data they actually recorded, and the FIT files go through the same
  importer as a manual upload.
- **Gap:** it is an unofficial client against Garmin's private endpoints, so a
  change on Garmin's side can break it; a sign-in needs the password for the run
  (never stored, session tokens cached instead); and it runs as a command today
  (`python -m app.scripts.garmin_import`), not on a schedule and not from a
  settings screen.

## The AI coach

- **Blocked:** openGym's Coach talks to a paid model provider (OpenAI, Anthropic,
  Gemini and others), each of which needs an account and a bill.
- **Used instead:** a local model through **Ollama** (MIT), reached over its
  OpenAI-compatible endpoint. `coach/` is openGym's own coach module, unchanged,
  so the behaviour is openGym's rather than a lookalike; the provider is set from
  the app's own admin screen.
- **Why:** no account, no per-token cost, and his training data never leaves the
  machine he already runs the app on. Ollama is the largest and simplest of the
  local runners, and its OpenAI-compatible endpoint means any other local server
  works too.
- **Gap:** the quality of the advice is the model's, and a small local model is
  weaker than a frontier one. It needs Ollama running and a model pulled (for
  example `ollama pull llama3.1`), which is a step he does once. The proxy and the
  service are tested; the Coach has not yet been exercised end to end with a live
  model in this build.

## Push notifications

- **Blocked:** the usual route for a web app's notifications is Firebase Cloud
  Messaging, which needs a Google Cloud project and its credentials.
- **Used instead:** the Web Push protocol directly, signed with **VAPID** keys this
  server generates on first use and keeps in its data directory (`pywebpush`,
  MIT/MPL). No account, no third party holding the delivery.
- **Why:** it is the standard the browsers implement, it needs nothing from him,
  and the keys belong to his instance.
- **Gap:** iOS Safari only delivers web pushes to an installed home-screen app, and
  a subscription dies silently when a browser clears its storage — the server
  removes a subscription that answers 404/410, but nothing tells the user to
  re-subscribe except the Settings row showing no devices.

## Single sign-on

- **Blocked:** SSO usually means an identity provider account somewhere, and
  openGym's own setup assumes one.
- **Used instead:** a **self-hosted** provider — Authentik, Keycloak or Zitadel,
  all open source and free — through a standard OIDC client: discovery,
  authorization code with PKCE and a nonce, and the id_token verified against the
  provider's own JWKS. Nothing needs an account with anyone.
- **Why:** it is the same protocol, so any provider he already runs or prefers
  works, and his identity data stays on his own machine like everything else.
- **Gap:** group-to-role mapping is not implemented: `oidc_allowed_groups` is
  reported to the admin panel but not enforced, and every profile a provider signs
  in gets an ordinary account. Configuring the client in the provider is a step he
  does once, by hand.
