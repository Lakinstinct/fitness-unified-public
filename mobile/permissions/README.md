# The permission disclosure, and how it stays true

One file says what this app asks a phone for: `mobile/permissions/catalog.json`. Everything a
person reads is generated from it plus the Android manifest, by `disclosure.py`. Nothing is
written twice.

```
AndroidManifest.xml  (project)      ┐
Capacitor packages   (lockfile)     ├─► disclosure.py merge ─► merged-manifest.json
Maven AARs           (gradle cache) ┘                              │
catalog.json  (the plain-English reasons, by hand) ────────────────┤
                                                                   ▼
                                                        disclosure.py generate
                                                                   │
        ┌──────────────────────┬──────────────────────┬────────────┴─────────┐
        ▼                      ▼                      ▼                      ▼
 docs/PERMISSIONS.md   web/src/permissions.  backend/…/permissions.json   docs/API-CONTRACT.md
                       generated.json        (GET /api/v1/permissions)    (generated section)
                                 │
                                 ▼
              views/PermissionSteps.jsx  →  one screen per ask at first start
```

## Why the merged manifest and not the project's own

`mobile/android/app/src/main/AndroidManifest.xml` is not the list that ships. Gradle merges every
AAR's manifest into it, so a dependency can add a permission the project never mentions. It already
does: `androidx.core` contributes `app.fitnessunified.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`,
which is why this disclosure counts 42 rather than the 41 the project declares. A hand-written list
would have missed it, and would go on missing the next one.

## Running it

```sh
# After a build: the authoritative path. This is what CI does.
python3 mobile/permissions/disclosure.py check \
  --merged-manifest mobile/android/app/build/intermediates/merged_manifest/debug/AndroidManifest.xml

# No build yet: merge the project manifest with the Capacitor packages and the AARs in the Gradle cache.
python3 mobile/permissions/disclosure.py merge
python3 mobile/permissions/disclosure.py generate

# No build and no cache: add --fetch-npm (npm registry) and --resolve-maven (Google Maven, Maven Central).
python3 mobile/permissions/disclosure.py merge --fetch-npm --resolve-maven
```

`generate` writes the four surfaces. `check` writes nothing and exits 1 when the built manifest and
the committed disclosure disagree, when a permission has no catalog entry, or when a catalog entry
names a permission the app no longer declares.

## The two ways a person meets this

**First start, one screen per ask.** The phone shows a screen per permission the first time the app
starts: an icon, the reason in one sentence, two or three ticks, one Continue that leads to Android's
own dialog, and a footnote. Nothing is listed up front, and a screen is skipped when the answer is
already given. The words come from `first_start` in `catalog.json` (except the two iPhone-era steps,
whose copy stays in the component because it is translated there); the check and the request behind
each screen live in `web/src/lib/onboarding-perms.js`, and `views/PermissionSteps.first-start.test.jsx`
fails if either half is missing.

**The full-list page, parked.** `docs/plan/permissions-page/` holds the page that lists everything at
once, with its README, its test and a render of it. It was built first and kept as an idea after he
chose the openGym flow. Its data is the same file the screens read, so reviving it needs only the
screen and its two doors.

## Adding a permission

1. Add it to the manifest (or add the dependency that adds it).
2. Run `merge`, then `generate`. It fails, naming the permission.
3. Write its entry in `catalog.json`: `short`, `group`, `feature`, `why`, `need`, `if_refused`,
   and `prompts` (whether Android ever shows a dialog). Keep `why` to one plain sentence about what
   it buys the person using the app.
4. Run `generate` again and commit all five files.

If it should also get a first-start screen, add it to `first_start` in the same file, list the
permissions it covers, and add its `state`/`request` to `lib/onboarding-perms.js`. The generator
refuses a screen that covers a permission the build does not declare, and the test refuses a screen
with nothing behind it.

Remove a permission and step 3 reverses: `check` fails until its catalog entry is gone too, so the
disclosure cannot go on claiming access the app no longer has.

## Limits worth knowing

- `--resolve-maven` approximates Gradle's resolution (declared graph, nearest version wins, test
  artifacts skipped). The CI check against the real merged manifest is what settles it.
- The reasons are English only. The app translates its own strings; these come from a generated
  file, so translating them means a locale file keyed by permission id. Not done yet.
- iOS is not covered. The Capacitor iOS project would need the same treatment from `Info.plist`
  usage descriptions before the iPhone app can claim the same disclosure.
