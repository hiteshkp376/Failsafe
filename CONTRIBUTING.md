# How we work in this repo

Team TECH BALLERS. Keep it simple.

## Branches
- `main` always runs. Never push half-finished work to it.
- Work on a branch named for your area: `sim-...`, `vision-...`, `web-...`, `firmware-...`, `docs-...`.
- Open a pull request into `main`. The `tests` check must be green before merging.

## Rules from the project brief
- **Do not delete or rewrite working modules.** Extend contracts with versioned fields. All tests (82 on 21 Dec) must keep passing; if a change forces a test change, say which test and why in the PR.
- **`failsafe/contracts.py` is the only coupling between modules.** Change it only in a PR that every teammate has looked at.
- **Offline first.** The demo must run with no internet and no CDN.
- **The safe controller is the only lamp authority.** A priority is a request, never a command.
- **Honesty.** Claim nothing unmeasured. Label simulated and replayed data as such. Quote numbers only from SUMO batch runs, never from the toy world.

## Never commit
- Model weights, datasets, raw video clips (see `docs/DOWNLOADS.md` for how to fetch them).
- Keys, certificates, `.env` files. Demo logins in the README are fine.

## Tag before big changes
Before a risky change (for example the SUMO swap), tag the last working demo:

```
git tag v1-demo
git push origin v1-demo
```

## Licences (decide before the repo goes public)
- UVH-26 weights are Apache-2.0; the Ultralytics YOLO code is AGPL-3.0. Check what that means for publishing our code.
- UVH-26 dataset is CC BY 4.0. Credit IISc (arXiv:2511.02563) on the slide and in the README.
