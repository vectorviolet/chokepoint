# Measuring and cutting desktop frame time
<!-- index | refs: #188, PR #223 | area: Performance -->

**Date:** 2026-12-05 · **Area:** Performance · **Issue:** [#188](https://github.com/vectorviolet/chokepoint/issues/188) · **PR:** [#223](https://github.com/vectorviolet/chokepoint/pull/223)

**Note (2026-12-27, [#266](https://github.com/vectorviolet/chokepoint/issues/266)):** the times
below labeled 1920x1080, and the runner numbers behind the ceilings, were measured on a 1024x768
canvas. The before/after comparisons are at that size.

## Context

The owner's screen runs at 165 Hz, so a frame has 6.06 ms. #12 and #40 measured the simulation
and drawing in isolation; nobody had timed the whole real frame in the scenes a player sees.
The rule from #12 applies: measure first, fix only what the numbers show, no gameplay change.

## Measuring

`scripts/benchmark_frame.py` times `Application._frame()` (input, update, draw, mouse, present)
in four scenes at two window sizes, with the frame cap off and the frame clock pinned to one
tick per frame (what the game does at exactly 165 FPS). How to run it is in
[docs/PERFORMANCE.md](../PERFORMANCE.md#frame-time-issue-188). Each row is its own Python
process, the median of 3 runs of 600 frames, so no row can affect another.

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

## Is there a leak? Is a second `Game()` slower?

A first pass of the benchmark showed a second `Game()` in one process about 40% slower than the
first. It did not reproduce: with the PC quiet, game, menu-then-game and game-then-game runs
give 1.8 to 1.9 ms for the game scene in every order (the slow run was another process
competing for the CPU). Checked for state that grows:

- a second to fourth `Game()` in one process: the same 32,000 objects, the same frame time;
- 3,000 frames of the game scene and 2,500 of the heavy scene: object counts flat (about
  32,200 and 37,000); the heavy scene's frame time creeps from 6.3 to 7.4 ms in the first 1,000
  frames and then stays there, because the fight (towers destroyed, blasts, decals) ramps up,
  not because anything piles up;
- six rounds of main menu -> new game -> 1,500 frames -> pause menu "Main menu" -> new game:
  about 30,500 objects every round (+-100, the last wave's stragglers), traced memory 0.1 to
  0.2 MB, game frame time 1.1 to 1.2 ms in every round.

So it is harmless: no change needed. The benchmark keeps each row in its own process anyway.

## More per-frame work cut, and a guard

With the profile's next items (counted with `sys.monitoring`, per steady frame, 30 enemies and
20 towers):

| per frame | before | after | how |
|---|---:|---:|---|
| `Font.render` | 4 | 0 | the tower shortcut digits 1-4 are rendered once (`tower_placement.py`; may conflict with #222) |
| `transform.rotate` (game scene) | 4.7 | 2.7 | a tank's turret uses the shared rotation cache in 2 degree steps instead of rotating every tick (heavy scene: 71 to 22) |
| `Surface(...)` (buy mode) | 1.2 | 0.2 | the placement range ring is a cache bounded to 16 MB of pixels, keyed by radius, color, width and blind spot (a ring over that alone is drawn each time) |

The tank turret is now drawn in 2 degree steps, like the ground towers' barrels (the shot's
flash still uses the exact angle). Times, 1920x1080, median of 3 runs:

| scene | mean before | mean after | worst 1% before | worst 1% after |
|---|---:|---:|---:|---:|
| menu | 1.38 | 1.19 | 3.56 | 4.98 |
| game | 1.96 | 1.86 | 5.28 | 4.53 |
| buy | 2.51 | 2.22 | 5.41 | 5.07 |
| heavy | 9.80 | 8.97 | 23.26 | 19.88 |

(menu's worst 1% is one 9.6 ms frame in 600; the run-to-run noise of the maximum is large.)

`tests/test_frame_work.py` keeps these from coming back without depending on timing: it counts
font renders and creations, `Surface` creations, rotations and scalings and runtime-Protocol
`isinstance` checks in a steady game frame and a steady buy-mode frame and fails above a budget.
It runs in the normal game-logic job. Counts that can't be zero: surfaces (a bomb's explosion
builds its frames when it lands, 0.2 per frame), rotations (a homing shell turns every tick it
flies, an enemy turns at path corners: 2.7 per frame) and smoothscale (bomb explosions, 0.3).
`.github/workflows/perf.yml` also times the frames on a runner after each push to main (not a
required check; it fails only above a loose ceiling, about 3x what a GitHub runner measured: menu 1.13, game 1.72, buy 2.28, heavy 6.17 ms).

## Left alone, and why

- The three realistic scenes fit the 6.06 ms budget, average and worst 1%.
- The heavy scene (about 10 times what a real wave spawns; the largest authored wave has 33
  enemies) stays over budget: what is left is the simulation (targeting loops in Python) and
  about 450 sprites and HP bars. Going further is the design decision named in PERFORMANCE.md
  (a lower tick rate or less frequent targeting), not a cheap fix.
- Buy mode's grid overlay (about 0.5 ms) could be cached, but it is within budget, and the
  buy HUD is being changed in #222.
- Homing shells and tank shells still rotate per tick (cosmetic, short-lived).
- In pygamine (not edited here): every HUD `GameObject` dispatches its draw and update through
  `_invoke_component_method`, about 90 calls per frame, a quarter of the game scene's profile.
