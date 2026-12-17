# The climb number: 29 m, 63 m, or something else

One GPX, the same run on both apps. 561 points, every one carrying `<ele>`, and no barometric or
pressure field anywhere in the file: the heights are GPS height, not air pressure.

## What each side does

- **Ours** (`backend/app/modules/activities/parsers/gpx.py`): walks consecutive points and adds a
  rise only when that single step is bigger than 0.5 m. On this file: **28.8 m up, 27.7 m down**,
  which is the 29 m / 28 m on the screen.
- **Endurain's** (`backend/app/modules/activities/computation.py`, `compute_elevation_gain_and_loss`):
  a median filter over 9 points, then a moving average over 21, then every step above 0.1 m is
  added. On this file: **63.1 m up, 69.6 m down**, which is its 63 m / 70 m.

## Every method on the same file

| method | gain | loss |
| --- | --- | --- |
| raw sum of every positive step | 83.3 | 83.3 |
| our rule: step > 0.5 m | 28.8 | 27.7 |
| step > 3 m | 0.0 | 0.0 |
| step > 5 m | 0.0 | 0.0 |
| 5-point average, then step > 3 m | 0.0 | 0.0 |
| Endurain: median 9 + average 21, then 0.1 m | 63.1 | 69.6 |
| hysteresis 3 m, raw heights | 64.0 | 64.7 |
| hysteresis 5 m, raw heights | 57.3 | 57.3 |
| 5-point average, then hysteresis 5 m | 56.3 | 58.0 |

A per-step threshold of 3 or 5 m counts nothing here: at 5 s sampling the climb arrives in steps
of 0.3 m or less, so the threshold has to be applied against the last *counted* point (hysteresis),
not against the previous sample. That is the trap both simpler rules fall into.

## Which number to trust

The run is a closed loop, so true gain and true loss are equal. Ours is balanced (28.8 / 27.7) but
misses real climbing, because a long steady climb in sub-0.5 m steps counts as nothing. Endurain's
is not balanced (63.1 / 69.6): 6.5 m of its total is smoothing residue, which is how a wobbling
signal turns into climb that never happened. Neither is right.

**Recommendation:** keep the raw heights, drop the per-step threshold, and count a climb once it
clears 5 m from the last counted point: **57.3 m up, 57.3 m down** on this file, balanced and
close to the shape of the route. It needs no filter windows, it is one small change in `gpx.py`,
and it cannot drift with the sampling rate the way a per-step rule does.

Fixing it properly means re-importing the affected activities to replace their stored totals, so
it is his call, not a quiet change.
