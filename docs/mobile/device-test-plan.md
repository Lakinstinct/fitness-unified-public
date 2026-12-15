# Device test plan

For the first install on Lakshan's phone. Ten minutes, no technical steps. Each line is something
he does and what he tells us. Nothing here needs a server: the app runs in openGym's local mode,
where the phone is the account.

## Before he starts

- Install the APK from the CI artifact. Android will warn that the file came from outside the Play
  Store; that is expected for a sideloaded build, and the warning is the one to allow.
- The package is `app.fitnessunified`, label "Fitness Unified". It replaces any earlier test APK.
- It needs about 240 MB free with the animations, or 500 MB during install.

## The checks, in order

1. **Does it open at all.** Launch it. What appears: openGym's home screen, a white page, or nothing?
2. **The home screen and tabs.** Can he move between the tabs, open a routine, scroll a list?
3. **Start a workout.** Pick a routine, start it, log one set with a weight and reps.
4. **Rest timer.** Start the rest. Does a countdown appear in the notification shade, does it
   survive him locking the screen, and does it beep or speak when it ends?
5. **Exercise animation.** Open an exercise. Does a picture or animation show, or a blank box?
6. **Finish the workout.** Does it save, and does it appear in history afterwards?
7. **Close and reopen the app.** Is the workout still there? This is the local store, the thing
   everything else depends on.
8. **Home screen widget.** Long-press the home screen, add the widget. Does it render, or show
   "problem loading widget"?
9. **Health Connect.** In the app's settings, turn on Health Connect and allow it. Does Android show
   the permission sheet, and does the app come back without an error?
10. **Text size.** Set the phone's font size to large, reopen the app. Is any text clipped?

## What to send back

For each number: worked, or what it said or showed. A photo of the screen is worth more than a
description when something looks wrong. The two that matter most are 1 and 7: if the app opens and
keeps its data, the shell is sound and everything else is features.

## Known gaps, so they are not reported as surprises

- No server sync yet, and no sign-in: the merged backend's mobile sign-in is not built.
- Wear OS watches are not supported yet, and Garmin watches are not either.
- Deep links do not open the app: no domain of ours is wired.
- The launcher icon is still openGym's artwork.

## Allowing Health Connect, in plain steps (for him)

This is the one thing he has to do on the phone himself, and only once per app.

1. Find out the Android version: Settings, About phone, Android version.
   - Android 14 or newer: Health Connect is built in, nothing to install.
   - Android 13 or older: install Health Connect from the Play Store first (Google's app, free).
2. Open the app, go to its Settings, and tap Health Connect.
3. Android shows its own permission screen listing what the app wants to read and write. Tap Allow
   all, or pick the parts he wants, then come back to the app. If he refuses something, the app
   simply shows less, and he can change it later from the same place.
4. For data from a Fitbit, a Xiaomi band or a Samsung watch: open that brand's app, find its Health
   Connect setting, and switch its sync on. Each brand words it slightly differently; it is usually
   under the app's own settings or profile section.
5. Nothing appears instantly. The brand's app syncs on its own schedule, so give it an hour, or a
   night's sleep, before expecting numbers.

If a step does not match what he sees, the useful thing to report is the exact wording on the
screen and which app it was in.
