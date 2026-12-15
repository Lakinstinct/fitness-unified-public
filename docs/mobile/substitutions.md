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

## 4. Exercise media at HD -> allowed now, with the author's written permission

- **Was blocked by:** Gym visual licensed the media to openGym only, and the notice allowed a
  non-commercial fork to keep only the unmodified 180 px set.
- **Now:** openGym's author wrote to us on 16 Dec 2026 granting use of his animations, stills, figure
  illustrations and app imagery, on the condition that the app is not sold (or only for nominal
  fees), and explicitly not requiring the credit to be kept. Asked again about the Gym visual media
  specifically, he confirmed the grant covers it: those visuals were bought with the rights to
  reproduce them and Gym visual places no restriction on them. We keep the credit and the notice
  anyway, because it is the honest thing to do and costs nothing.
- **How a higher tier ships:** the workflow stages whatever folder `MEDIA_DIR` names, with
  `MEDIA_CLIP_EXT=webp` for animated-WebP sets, instead of the 180 px default.
- **Still not done, and it is a delivery question rather than a licence one:** the higher sets are
  not in openGym's repository, and they must not be pulled out of an App Store build, where they are
  in-app purchases. They come from the author as files or a link.
- **Not covered by the permission:** selling the app, and any media whose rights are not the
  author's to grant. Both are recorded here rather than assumed.

## 5. Launcher icon -> our own mark

- **Blocked by:** the merged product has no brand assets, and openGym's logo is theirs.
- **Used instead:** a barbell drawn as plain rectangles, generated in this repository at every
  density and for every icon variant the app offers, in the app's own dark with openGym's lime
  accent. Source: `mobile/android/app/src/main/res/mipmap-*` and
  `drawable/ic_launcher_foreground.xml`.
- **Licence:** our own geometry, nothing borrowed, no attribution owed.
- **Not covered:** it is a placeholder mark, not a designed brand. Reversal: replace the mipmaps.
