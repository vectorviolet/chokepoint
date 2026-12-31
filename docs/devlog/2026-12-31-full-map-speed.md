# A map full of towers at full speed
<!-- index | refs: #303, PR #304 | area: Performance -->

**Date:** 2026-12-31 · **Area:** Performance · **Issue:** [#303](https://github.com/vectorviolet/chokepoint/issues/303) · **PR:** [#304](https://github.com/vectorviolet/chokepoint/pull/304)

## Context

The owner filled the whole map with upgraded heavy cannons, about 1,300 of them. The game dropped to
about 15 FPS and into slow motion: one simulation tick took 7 to 8 ms, and the game needs 165 of
them a second. Most of the time went into asking, for every tower on every tick, which enemy is
nearest, and into drawing (and, zoomed out, scaling) every platform and turret one by one.

## Options

| Option | Verdict |
|---|---|
| A limit on the number of towers | Rejected by the owner: not a good rule for players |
| Fewer ticks, or targeting less often | Rejected: it changes who is shot and when |
| Work out once which towers can reach the road | Rejected: it would tie targeting to the enemies staying exactly on the path. Noting which cells have enemies nearby gives nearly the same gain and assumes nothing |
| Bake all platforms into one picture under the turrets | Rejected: a turret or muzzle flash reaches over the next tile, where the next tower's platform covers it, so the picture would change |
| Batches in the old order, with kept sprites | **Chosen** |

## Decision

Claude's choice, within the owner's condition that nothing about the game changes: the same targets,
shots, money, saves and picture, only less work. What was done, the numbers and how it was
checked are in [docs/PERFORMANCE.md](../PERFORMANCE.md#a-map-full-of-towers-issue-303).

## Result

On a copy of the owner's run the simulation load went from about 130% to about 40%, so x4 keeps real
time. The highest sustainable frame rate, from slow motion before, is about 90 FPS at zoom 1 and 68
zoomed out in a slow minute of the test PC, and more in a quiet one. This is headless: a real window
adds the time to show the frame.

`scripts/benchmark_frame.py` has two new scenes, `full` and `full_out`, so a slowdown shows.
