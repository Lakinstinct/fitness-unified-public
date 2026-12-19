# The place on an activity

Endurain's activity header reads "BENGALURU, INDIA - 14 Dec 2026, 12:00 PM". The
date was ours already; the place was not, and it is the last field of stage 3 in
`docs/PARITY-PLAN.md`. This is what was built and why it is shaped this way.

## What happens at import

`backend/app/modules/activities/geocode.py` takes the first usable position in the
file, asks Nominatim's reverse endpoint for the settlement there (zoom 10, so a
city rather than the road outside the door), and stores `Bengaluru, India` on the
activity. The field is `activities.place`, added by migration `a3f9c21b7d40`.

The label is the settlement name and the country. Nominatim names a settlement
under whichever key fits it (`city`, `town`, `village`, `municipality`, `hamlet`,
then `county`, `state_district`, `state`), so the first present wins. A place with
no settlement at all, such as a hill or a lake, falls back to the first part of its
display name. Case is left as Nominatim returns it; the header uppercases it.

## The three constraints

**Nominatim's policy.** One request a second, an identifying User-Agent, no bulk
querying. `_wait_for_slot()` holds the whole process to that rate, holding its lock
across the sleep so two imports finishing together queue instead of both going.
The agent is `FU_GEOCODE_USER_AGENT`; put a real contact in it before a public
deployment.

**Never fail an import.** A timeout, a 503, a rate limit or a broken answer leaves
the place empty and logs one line. `importer.persist` wraps the lookup so no
geocoder problem can fail an import that otherwise worked, and there is a test for
exactly that.

**Never look the same place up twice.** `geocode_places` caches the answer per
rounded coordinate: three decimals, about 110 m. Every morning run from the same
park is one request, ever. A row with an empty place is an answer too (open water,
unmapped ground), so it is not asked again either. A failed request is *not*
cached, so an outage does not become permanent.

A file with no usable position gets no place and no request: a treadmill run, or a
watch that never got a fix and wrote 0,0, which would otherwise put every indoor
session in the Gulf of Guinea.

## Backfill

Activities imported before the column existed have no place. The backfill is a
command rather than part of the migration, because a migration must not call the
network and a real database takes minutes at one request a second:

```bash
python -m app.scripts.backfill_places --dry-run   # what it would look up
python -m app.scripts.backfill_places --limit 50  # one batch, then look again
python -m app.scripts.backfill_places             # the rest
```

It only ever writes a place, never clears one, so it is safe to stop and start, and
the cache means activities that started at the same place cost one request between
them.

## What it does not do

- No lookup when the screen opens. The place is fixed at import, so the header
  never waits on the network. Moving a place would mean clearing the column and
  running the backfill.
- No place for an activity with no positions, and no guessing from the user's
  profile or the previous activity.
- Not used for anything but display: no filtering, no search, no statistics.
