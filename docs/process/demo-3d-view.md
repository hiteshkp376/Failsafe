# FailSafe Signal 3D view (updated 25 Dec 2026, afternoon)

> **Repo status:** `FailSafe-3D-offline.html` and the Python controller files that run inside it are on Hitesh's laptop and are **not in this repo yet**.

One file for the presentation: `FailSafe-3D-offline.html`. Double-click it in Chrome or Edge. No server, no internet, no Python to install, no phone page. It is separate from the v5 demo (`run_demo.py`) and shares nothing with it. Our Python controller files run inside the page.

## What is in it
- Three signalled junctions with roundabouts, clockwise Indian mixed traffic, hardware at real size.
- **Yellow:** the lamps change green, yellow (3 s), all-red (2 s), then the other road turns green. Four signal heads at the bottom show J2 live.
- **Sensors view:** camera on every signal pole, radars on poles in the median. Each radar says "vehicles standing" or "clear". Yellow bar = queue end from camera and radar together, white bar = true queue end.
- **Radar count:** road length / spacing, rounded up. 1000 / 200 = 5, 300 / 200 = 2. Set both on the page. "Build a queue" holds the west road on red and sends more vehicles.
- **Convoy by metres:** cars = (length + 4) / (4.7 + 4), rounded down. 100 m = 11 cars, 150 m = 17, 300 m = 34. At least 4 m between cars.
- **Level 5:** choose pickup and drop, the control room accepts, the whole path turns green, the ambulance leaves, each junction goes back to normal after the crossing.

## Choices to know about
- The safe controller normally allows 90 s of green. Only a path the control room accepted may be longer: level 5 up to 300 s, convoy up to 180 s. Without this, a level 5 path lost its green on the way and 150 m convoys were cut in two. The firmware still has 90 s.
- The convoy hold differs from the 35 s limit in the main demo.

## Measured in this simulation (not real roads, do not quote as traffic results)
- Level 5: 96 trips. The path was green after 21 s at most, never lost its green before the crossing, 0 s at red. Standing behind other vehicles although green: 0.1 to 3.3 s on average, 10 s at worst.
- Convoy: 48 runs with 100, 150 and 300 m, none cut in two.
- 8 mixed runs with ambulances, convoys, faults and wrong-way riders: crossing roads were never green together.
- 45 tests pass. The offline page was clicked through in Chrome on Linux with no web requests.

## Known
- Vehicles sometimes overlap a little near stop lines (left as it is, as decided).
- Traffic, camera, radar and battery are simulated. One camera and radars per road are drawn, none is connected.
- Not tested: smoothness on a real graphics chip, Windows.

Credits for models and textures are on the page and in `CREDITS_3D.md` (some are CC BY, keep them).
