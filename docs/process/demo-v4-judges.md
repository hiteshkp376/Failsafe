# FailSafe demo v4: judges' dashboard, ride comparison, pitch deck (24 Dec 2026)

> **Repo status:** the v4 code described here is on Hitesh's laptop and is **not in this repo yet**. The repo still holds the v1 demo (82 tests).

Package: `failsafe-demo-v4.zip`. Deck: `FailSafe_Signal_Pitch.pptx` (11 slides, speaker notes).
Run as before: `python run_demo.py --sumo --scale 0.04`.

## What changed
- New plain-language dashboard at `/`. Old detailed one at `/engineer`. Comparison charts removed from both, J1-J7 line removed, map smaller, zooms in on the ambulance.
- Rides (priority on / priority off / ordinary timers) start from one saved SUMO moment per traffic pattern. Last ride shown as a grey ghost. Two rides are compared only if the setting differs.
- "Play the race": recorded real runs of all 10 patterns. Re-record: `scripts/record_rides.py`.
- Ambulance and convoy phone pages restyled, same functions.
- First ride of a pattern takes about 30 s to prepare, then about 4 s. Click each pattern once before the judges come.

## Results: class 5, 10 patterns, identical starting traffic
| | Ordinary timers | Priority off | Priority on |
| --- | --- | --- | --- |
| Average, 2.5 km | 17.6 min (lower limit, 4 of 10 not arrived after 23 min 20 s) | 8.4 min | 5.9 min |

- Can claim: for the highest class, priority on beat priority off in 10 of 10 patterns (p = 0.002).
- The 22 Dec batch mixed all five classes; there priority alone showed no clear difference. Do not claim it for every class.

## Radar, for judges
Radar detects vehicles when rain or darkness spoils the camera. It does not find the ambulance (phone GPS does). Neither camera nor radar is connected: the simulator supplies vehicle counts, and each sensor can be switched off to show the fallback.

## Open
- Not yet run on the Windows laptop. Phone GPS over hotspot not tested.
- Road speed limits in the map are up to 100 km/h, so the ambulance page can show 90+ km/h.
- Destination hospital not confirmed. STM32 lamps not connected.
