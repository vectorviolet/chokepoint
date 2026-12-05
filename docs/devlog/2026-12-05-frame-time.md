# Measuring and cutting desktop frame time
<!-- index | refs: #188, PR #223 | area: Performance -->

**Date:** 2026-12-05 Â· **Area:** Performance Â· **Issue:** [#188](https://github.com/vectorviolet/chokepoint/issues/188) · **PR:** [#223](https://github.com/vectorviolet/chokepoint/pull/223)

## Context

The owner's screen runs at 165 Hz, so a frame has 6.06 ms. #12 and #40 measured the simulation
and drawing in isolation; nobody had timed the whole real frame in the scenes a player sees.
The rule from #12 applies: measure first, fix only what the numbers show, no gameplay change.

## Measuring

`scripts/benchmark_frame.py` times `Application._frame()` (input, update, draw, mouse, present)
in four scenes at two window sizes, with the frame cap off and the frame clock pinned to one
tick per frame (what the game does at exactly 165 FPS). How to run it is in
[docs/PERFORMANCE.md](../PERFORMANCE.md#frame-time-issue-188). Each row is its own Python
process, the median of 3 runs of 600 frames: a second `Game()` built in the same process ran
about 40% slower than the first, which made the numbers depend on the order of the scenes.

Cost centers (cProfile, `--profile`) before the fix:

| scene | top costs |
|---|---|
| menu | blits of the demo battle and the overlay; nothing stands out |
| game | blits (map and HUD), the HUD objects' component dispatch (pygamine) |
| buy | the grid overlay (about 0.5 ms), the range ring; the rest is the game scene |
| heavy | `typing` protocol checks: `isinstance(enemy, ArmedEnemy)` was about 40% of the profile (several calls per enemy per frame, 180,000 per 200 frames), then targeting, blits, HP bars |

## Fix: a cheap "is this enemy armed" check

`isinstance(x, SomeRuntimeProtocol)` is slow in Python (it goes through `typing`, `inspect` and
`getattr_static` for every member). `battle.py` asked it for every enemy in every tick and every
draw. `domain.protocols.is_armed()` gives the same answer for the game's enemy classes: it
looks the two methods up once per class (`lru_cache`, at most 64 entries, one per enemy class,
so there is nothing to invalidate) and checks the `bullets` list on the instance each time.
One difference: a method set on a single instance (not on its class) doesn't count any more.

Times in ms, 1920x1080, median of 3 runs, this PC (i7-13620H, dummy video driver, so the
real present step is not included):

| scene | mean before | mean after | worst 1% before | worst 1% after |
|---|---:|---:|---:|---:|
| menu | 1.47 | 1.21 | 4.56 | 3.39 |
| game (30 enemies, 20 towers) | 2.18 | 1.79 | 4.96 | 4.43 |
| buy (placing a tower) | 2.72 | 2.37 | 5.66 | 5.15 |
| heavy (300 enemies, 150 towers) | 17.32 | 9.57 | 32.55 | 20.34 |

## Left alone, and why

- The three realistic scenes fit the 6.06 ms budget, average and worst 1%.
- The heavy scene (about 10 times what a real wave spawns; the largest authored wave has 33
  enemies) stays over budget: what is left is the simulation (targeting loops in Python) and
  about 450 sprites and HP bars. Going further is the design decision named in PERFORMANCE.md
  (a lower tick rate or less frequent targeting), not a cheap fix.
- Buy mode's grid overlay (about 0.5 ms) could be cached, but it is within budget, and the
  buy HUD is being changed in #222.
- In pygamine (not edited here): every HUD `GameObject` dispatches its draw and update through
  `_invoke_component_method`, about 90 calls per frame, a quarter of the game scene's profile.
