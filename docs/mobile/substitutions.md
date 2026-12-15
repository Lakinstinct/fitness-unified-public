# Substitutions: what was blocked, what was used instead

Every item that needed a paid account, a licence or hardware. For each: what blocked it, the free
or open replacement, its licence and attribution, and what the replacement does not cover.

## 1. Wear OS watch app -> Health Connect

- **Blocked by:** hardware. He owns no watch, so a watch app can be compiled but never tested, and
  distribution is either Play (fee, review, and openGym's store exception does not extend to forks)
  or adb sideloading by hand.
- **Used instead:** Health Connect, Android's own health store, which is already in the app
  (`HealthConnectPlugin`, `HealthRead`, `HealthWrite`). A Wear OS watch's data reaches it through the
  watch's companion app, so the phone side of "what my watch recorded" works with no watch app of
  ours.
- **Licence:** the Android platform API. No third-party licence, no attribution owed.
- **Not covered:** logging a set from the wrist, controlling a workout from the watch, and live
  heart rate from the watch during a session. Those need a watch app, and openGym's own module is
  AGPL-3.0, so it is the right thing to port if a watch ever appears (see `decisions.md` 12).

## 2. Garmin Connect IQ watch app -> Garmin Connect through the backend, and Health Connect

- **Blocked by:** openGym's Connect IQ listing is theirs; a fork needs its own Garmin developer
  account and store review, and the phone-side link is useless without a watch app to talk to.
- **Used instead, first route:** Endurain's backend already has a Garmin module that signs in to the
  user's **own** Garmin Connect account with the `garminconnect` Python client and stores per-user
  tokens, MFA included. That needs no Garmin developer programme: it is his account, not an
  application to Garmin. This corrects an earlier claim of mine that a developer account was
  required; reading `backend/app/modules/garmin/service.py` settled it.
- **Used instead, second route:** where the Garmin Connect app writes to Health Connect, his
  activities arrive through Health Connect too, which the phone app already reads.
- **Licence:** `garminconnect` is MIT (see its repository for the exact text). The Garmin Connect
  service itself is governed by Garmin's terms, and the client is unofficial.
- **Not covered:** a watch app on the wrist, and set-by-set logging from a Garmin watch. The
  unofficial client can break when Garmin changes their API, which is a risk of the route rather
  than of our code.

## 3. Deep links -> our own URI scheme

- **Blocked by:** an https App Link needs a domain, and a domain costs money. openGym's filters
  claim `opengym.ch` and the `opengym://` scheme, which belong to upstream and cannot be reused.
- **Used instead:** the app answers `fitnessunified://` through the `LinkEntry` activity alias. It is
  free, needs no domain, and works from a QR code, an NFC tag or a chat message.
- **Licence:** none; it is our own identifier.
- **Not covered:** a plain https link opening the app from a browser without an "open with" prompt.
  That needs an App Link, which needs a domain and an `assetlinks.json` served from it. Reversal: one
  manifest block once a domain exists.

## 4. Exercise media at HD -> openGym's 180 px set, and a licence-free option for later

- **Blocked by:** Gym visual licensed the media to openGym only. The 240/360 px sets exist only
  inside openGym's packages and may not be extracted; a non-commercial fork may keep the
  **unmodified 180 px** media with the notice.
- **Used instead:** openGym's 180 px stills and animations, fetched at a pinned commit, staged into
  the build, with `NOTICE.md` travelling beside them.
- **Licence:** Gym visual, for openGym only; our use rests on the non-commercial fork allowance, so
  the app cannot be sold or published as a commercial product with the media in it.
- **If a licence-free set is ever wanted:** `free-exercise-db` (public domain exercise images and
  names) or `wger` (CC-BY-SA 4.0) are the open options, with attribution in both cases.
- **Not covered by those substitutes:** they have no animations, cover a different exercise list, and
  mapping their entries to openGym's exercise ids is real work. That is why the 180 px set stays for
  now.

## 5. Launcher icon -> our own mark

- **Blocked by:** the merged product has no brand assets, and openGym's logo is theirs.
- **Used instead:** a barbell drawn as plain rectangles, generated in this repository at every
  density and for every icon variant the app offers, in the app's own dark with openGym's lime
  accent. Source: `mobile/android/app/src/main/res/mipmap-*` and
  `drawable/ic_launcher_foreground.xml`.
- **Licence:** our own geometry, nothing borrowed, no attribution owed.
- **Not covered:** it is a placeholder mark, not a designed brand. Reversal: replace the mipmaps.
