# Performance: hundreds of enemies and towers

Spike test for issue #12: how the frame rate holds up with hundreds of enemies
and towers, measured with `scripts/benchmark_load.py`. This document records
the numbers and the hotspots behind them. Each fix listed below was first tried
only as a monkeypatched prototype so it could be measured. Fixes 2 and 3 (grid
targeting) are now implemented, in issue #40; see
[Grid targeting](#grid-targeting-issue-40) for their before/after numbers.

**Note (2026-12-27, [#266](https://github.com/vectorviolet/chokepoint/issues/266)):** every
headless result below that is dated earlier was measured on a 1024x768 canvas (the dummy
driver's screen), not the size it states, so its draw and frame times are too low for
1920x1080. The scripts now measure the size they are asked for and fail otherwise.

## How to run it

From the repo root:

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_load.py
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_load.py --profile
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_load.py \
    --loads 100x50 --speeds 4 --zooms fit --frames 300
```

The default run takes about 80 s (90 s with `--profile`). Options:
`--loads` (pairs of enemies x towers, default `30x20,100x50,300x150,600x300`),
`--speeds` (`1,4`), `--zooms` (`1` or `fit`, the farthest zoom-out that shows the
whole map), `--frames` (120 measured frames per scenario), `--warmup` (20),
`--seed` (12) and `--profile` (cProfile the last scenario in a separate run).
Like the smoke test, the script sends every save to a temporary folder and fails
if the real `saves/` changes. `tests/test_benchmark_load.py` runs it at tiny
counts in CI.

## Method

- A real `Game()` on the game panel, 1920x1080, waves off, lives infinite.
- **Enemies:** seeded random points along the path. Types 1 to 6 are weighted
  4:3:2:2:1:1, so tanks are included, at wave level 15 with HP x5 so most of them
  survive the measured frames. Between frames, outside the timed sections, any
  enemy that was killed or escaped is replaced, so the count stays fixed.
- **Towers:** all four types in round-robin order, ground towers at max level.
  Ground towers go on the build tiles nearest the path. Planes (type 4) fly
  across the map at seeded random rows. Destroyed towers and planes that have
  left the map are replaced between frames.
- **One frame** is one `_tick()` (simulation) plus one `draw()` (the whole frame,
  HUD included), and each is timed separately with `perf_counter`. The table
  reports the mean, p95 and max in ms over 120 frames.
- **Fixed tick:** `TICKS_PER_SECOND = 165`, the frame cap the speeds were tuned at (the
  default cap on a 165 Hz screen; the Frame rate setting picks another), so
  at 165 FPS one tick runs per frame. **Speed x4 does not run more ticks.** Each
  tick advances game time by `TICK_MS * speed` and moves things `speed` times
  farther, so x4 means more shots, hits, kills and sounds per tick. At a display
  rate of f FPS, a frame runs 165/f ticks.
- **Sim load** is `165 * tick_mean / 1000`, the share of each real second spent
  simulating. At 100% or more the simulation can't keep real time at any frame
  rate, and the game falls into slow motion. Per frame, the backlog is capped at
  `MAX_FRAME_MS` = 250 ms.
- **FPS** is the highest frame rate at which the simulation still keeps real
  time: `(1000 - 165 * tick) / draw`, capped at 165, or "slow-mo" when the sim
  load is 100% or more. "FPS (p95)" applies the p95 tick and draw to every frame,
  so it is a pessimistic bound.
- **Headless caveat:** the dummy video driver draws into a software surface and
  never presents it to a screen. Draw times here therefore understate the cost
  on a real display. The simulation numbers are unaffected.
- Run-to-run noise is about 10 to 15% on means. Maxima are single frames and
  noisy.

## Machine

| | |
|---|---|
| CPU | 13th Gen Intel Core i7-13620H (10 cores / 16 threads) |
| RAM | 24 GB |
| OS | Windows 11 Education 10.0.26200 |
| Python | CPython 3.13.14 |
| pygame-ce | 2.5.7 (SDL 2.32.10), `SDL_VIDEODRIVER=dummy` |
| Commit | `origin/main` at 7716508 |

## Results (baseline, 2026-10-26)

Times are in ms.

| enemies | towers | speed | zoom | tick mean | tick p95 | tick max | draw mean | draw p95 | draw max | sim load | FPS (mean) | FPS (p95) | kills |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 20 | x1 | 1 | 0.64 | 0.93 | 5.67 | 2.06 | 2.66 | 5.47 | 11% | 165 | 165 | 0 |
| 30 | 20 | x4 | 1 | 1.18 | 3.54 | 17.09 | 2.43 | 3.12 | 4.57 | 20% | 165 | 133 | 1 |
| 30 | 20 | x1 | fit | 0.64 | 0.96 | 5.28 | 2.62 | 3.42 | 4.09 | 11% | 165 | 165 | 0 |
| 30 | 20 | x4 | fit | 1.24 | 4.72 | 12.28 | 2.97 | 5.17 | 8.65 | 20% | 165 | 43 | 1 |
| 100 | 50 | x1 | 1 | 2.63 | 3.48 | 23.44 | 2.83 | 3.86 | 5.44 | 43% | 165 | 110 | 0 |
| 100 | 50 | x4 | 1 | 4.46 | 16.85 | 40.50 | 3.02 | 4.05 | 10.23 | 74% | 87 | slow-mo | 2 |
| 100 | 50 | x1 | fit | 2.47 | 3.13 | 18.18 | 3.44 | 4.64 | 5.56 | 41% | 165 | 104 | 0 |
| 100 | 50 | x4 | fit | 4.55 | 16.85 | 42.72 | 3.86 | 4.97 | 8.72 | 75% | 65 | slow-mo | 2 |
| 300 | 150 | x1 | 1 | 14.49 | 17.50 | 60.65 | 3.88 | 4.64 | 8.33 | 239% | slow-mo | slow-mo | 0 |
| 300 | 150 | x4 | 1 | 21.36 | 60.87 | 125.74 | 4.96 | 7.06 | 13.01 | 353% | slow-mo | slow-mo | 2 |
| 300 | 150 | x1 | fit | 15.86 | 20.55 | 82.07 | 6.56 | 8.61 | 9.32 | 262% | slow-mo | slow-mo | 0 |
| 300 | 150 | x4 | fit | 21.57 | 64.95 | 152.02 | 7.77 | 9.87 | 10.48 | 356% | slow-mo | slow-mo | 2 |
| 600 | 300 | x1 | 1 | 48.41 | 56.51 | 137.72 | 5.86 | 7.64 | 9.33 | 799% | slow-mo | slow-mo | 0 |
| 600 | 300 | x4 | 1 | 66.55 | 150.32 | 304.20 | 8.60 | 11.80 | 14.89 | 1098% | slow-mo | slow-mo | 19 |
| 600 | 300 | x1 | fit | 53.71 | 64.54 | 137.94 | 11.56 | 14.29 | 19.21 | 886% | slow-mo | slow-mo | 0 |
| 600 | 300 | x4 | fit | 66.39 | 157.01 | 306.00 | 14.38 | 18.57 | 20.98 | 1095% | slow-mo | slow-mo | 19 |

### What this means

- **Real play is fine on average.** The largest authored wave (25) has 33
  enemies, and they spawn over time, so fewer than that are alive at once.
  Endless mode grows waves past wave 30. A late-game defense is assumed to have
  roughly 20 to 40 towers. The `30 x 20` rows
  use about 11 to 20% of the simulation budget and run at 165 FPS.
- **There are stutter spikes even at real-game sizes.** Single ticks of 5 to 17
  ms at `30 x 20`, and 18 to 43 ms at `100 x 50`, against a 6 ms frame at 165
  FPS. They come from shot sounds (hotspot 2 below), they are worst at x4, and
  they show up as hitches whenever several towers fire in the same tick.
- **The simulation, not drawing, is what breaks first.** At `100 x 50` x4 the sim
  load is about 75%. At `300 x 150` and above, the game can't keep real time
  (240% to 1100% load) and would run in slow motion. Drawing stays under 15 ms
  even at `600 x 300` (headless).
- **Zooming out to fit the whole map adds about 25 to 100% to draw time**, because
  every sprite is rescaled every frame (hotspot 4 below).

## Hotspots

Profile of `600 x 300`, x4, zoom fit, 120 frames (run with `--profile`;
profiler overhead roughly doubles the times):

| function | tottime | cumtime | calls | note |
|---|---:|---:|---:|---|
| `GroundTower.work` | 6.1 s | 10.6 s | 27k | 70% of the whole tick |
| `Vector2.length` | 2.2 s | 2.2 s | 16.5M | called from `work`: one per tower-enemy pair per tick |
| `Tank._nearest_tower` | 1.8 s | 2.8 s | 12k | |
| `BaseTower.max_hp` | 0.7 s | 0.7 s | 3.6M | property, called from `_nearest_tower` |
| `SoundManager.play_sound` | 1.1 s | 1.1 s | 675 | **1.7 ms per call** |
| `pygame.transform.rotate` | 0.8 s | 0.8 s | 44k | towers re-rotate every tick |
| `scale_by` / `transform.scale` | 1.1 s | 1.1 s | 182k | every sprite, every frame, when zoom is not 1 |

1. **Tower targeting is O(towers x enemies) every tick.**
   `GroundTower.work()` builds a list of `enemy.position - self.position` vectors
   and a list of their `.length()` values for **every** enemy, for every ground
   tower, on every tick. That is about 135,000 pairs per tick at `600 x 300`.
2. **Every shot loads its sound from disk.**
   `pygamine.SoundManager.play_sound()` calls `mixer.Sound(path)`, which reads
   and decodes the file each time a tower fires (about 1.7 ms per shot). This
   causes the tick spikes even at real-game sizes, and the cost multiplies at
   x4. It lives in the **pygamine submodule**.
3. **Tank targeting is O(tanks x towers)**, and it reads the `max_hp` property,
   which indexes the config, for every tower and every tank on every tick.
4. **Rotation and zoom scaling are recomputed every frame.**
   `rotate_to_delta()` calls `pygame.transform.rotate` on every tick, even when
   the angle hasn't changed. When zoom is not 1, `Camera.scale_image()` rescales
   every sprite's image on every frame (pygamine).

## Proposed fixes (measured as prototypes)

Each fix was monkeypatched in at runtime by a throwaway script, with no change to
the repo, and measured with the same benchmark. The ms values are tick means,
with the p95 in brackets, at zoom 1. Each column is a separate run, so allow
for 10 to 15% noise.

| scenario | baseline | + sound cache | + sound, grid, tank | all five |
|---|---:|---:|---:|---:|
| 30 x 20, x4 | 1.18 (3.54), max 17.1 | | 0.61 (0.91), max 3.8 | 0.61 (0.97) |
| 100 x 50, x1 | 2.63 (3.48), max 23.4 | 2.32 (3.43), max 4.8 | 1.77 (2.50), max 4.0 | 1.41 (2.25) |
| 100 x 50, x4 | 4.46 (16.85) | 3.97 (5.04) | 2.32 (3.81) | 2.13 (3.45) |
| 300 x 150, x1 | 14.49 (17.50) | | 6.70 (9.53) | 5.85 (8.35) |
| 600 x 300, x1 | 48.41 (56.51) | 47.89 (56.33) | 14.94 (19.51) | 13.01 (16.29) |
| 600 x 300, x4 | 66.55 (150.32) | 54.17 (66.97) | 19.17 (29.90) | 17.74 (26.71) |
| 600 x 300, x1, fit: draw | 11.56 | | 11.23 | 8.40 |

In priority order:

1. **Cache `mixer.Sound` objects per path** in `pygamine.SoundManager.play_sound`
   (or in `GameAudio.play_sfx`), loading each file once. This removes the tick
   spikes at every load (the `100 x 50` x4 tick p95 goes from 16.9 to 5.0 ms) and
   is the one fix that matters for today's real game. It is a small change, but
   it is in the **pygamine submodule**, so it needs its own submodule PR.
2. **A spatial grid for tower targeting** (done in #40, see below). Once per tick, bucket enemies into
   128 px cells. Each tower then scans only the cells its range covers, and
   compares `distance_squared_to` against `range**2` without building lists.
   The behavior is the same: it picks the nearest enemy within range. This
   brought `600 x 300` from 48 to 20 ms per tick by itself, and from 48 to 15 ms
   together with fixes 1 and 3. Just switching to `min(...,
   key=distance_squared_to)` without the grid gained only about 20%, because
   the cost is the Python loop over every pair.
3. **Tank targeting** (done in #40, with a grid of the towers): skip planes with a cheap check (`hp is None` or the
   tower type) instead of the `max_hp` property, and use `distance_squared_to`.
   This is a small additional gain, included in the "+ sound, grid, tank" column.
4. **Skip re-rotating** when the whole-degree angle hasn't changed (in
   `RotatableObject.rotate_to_angle`), and **cache scaled images per zoom
   level** in `Camera.scale_image` (pygamine), for example in a `WeakKeyDictionary`
   keyed by surface. Together these cut `fit` draw time at `600 x 300` from
   11.6 to 8.4 ms. They help only when zoomed out or with many towers, so they
   are low priority.

Even with all five fixes, `300 x 150` sits at about 100% sim load. That count
is about 10 times what the game spawns, and the remaining cost is spread across
enemy movement, projectiles and draws. Going further would mean a design change,
such as a lower `TICKS_PER_SECOND` (which needs retuning all per-tick speeds) or
targeting less often than every tick. That is a design decision, outside the
scope of this spike.

**Recommendation:** fix 1 (sound cache) is worth doing now, because it removes
the hitches players can actually hit. Fixes 2 and 3 are worth doing if endless
mode, or later waves, are meant to grow to 100 or more enemies on screen. Fix 4
is optional.

## Grid targeting (issue #40)

Ground towers and tanks now find their targets through per-tick spatial grids
(`src/gameplay/combat/targeting.py`, cells of 128 px):

- **Towers -> enemies.** `BattleSimulation._update_towers` buckets the enemies
  once per tick (lazily, on the first query) into an `EnemyGrid`, and each
  ground tower scans only the cells its range covers. A cheap squared-distance
  check against `range**2` (with a tiny margin) skips everything clearly out
  of range. The few candidates left are compared with the same
  `(enemy.position - tower.position).length()` as before, so the choice is
  exactly the old one: the nearest enemy, the first in the list on a tie,
  in range up to and including `range`. Enemies killed earlier in the same
  tick are removed from the list, and the grid rebuilds when it sees the list
  shrink, so they're never picked.
- **Tanks -> towers.** `_update_enemies` builds a `TowerGrid` of the targetable
  towers (planes left out once per tick, instead of reading the `max_hp`
  property per tank per tower). A tank searches rings of cells outward from
  its own until no unsearched cell can hold a closer tower. It still returns
  the nearest tower at any distance (it aims at it even when out of range),
  the first in the list on a tie, with the old squared distance.
- Retargeting still happens every tick, at the same tick rate.

`tests/test_targeting.py` keeps the old algorithms as reference
implementations and checks that the grids pick the same enemy or tower, with
the same distance, on thousands of seeded random layouts (exact ties, points
on cell borders and on the range boundary, kills between towers), and that the
menu demo's battle with tanks added plays out identically, tick by tick, with
the grid and with the old scans.

### Before / after

`scripts/benchmark_load.py` with default options, same machine as above,
2026-10-27. "Before" is `feat/4-bomb-impact-fx` at 52a7069 (the branch #40 is
built on), "after" is the same plus the grids. Times are tick times in ms.

| enemies | towers | speed | zoom | tick mean before | tick mean after | tick p95 before | tick p95 after | sim load before | sim load after |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 20 | x1 | 1 | 0.29 | 0.44 | 0.34 | 0.51 | 5% | 7% |
| 30 | 20 | x4 | 1 | 0.37 | 0.62 | 0.53 | 0.86 | 6% | 10% |
| 30 | 20 | x1 | fit | 0.27 | 0.33 | 0.36 | 0.39 | 4% | 5% |
| 30 | 20 | x4 | fit | 0.34 | 0.74 | 0.53 | 1.17 | 6% | 12% |
| 100 | 50 | x1 | 1 | 2.26 | 2.21 | 2.66 | 3.03 | 37% | 36% |
| 100 | 50 | x4 | 1 | 2.82 | 1.79 | 4.22 | 2.75 | 47% | 29% |
| 100 | 50 | x1 | fit | 2.37 | 1.90 | 2.80 | 3.36 | 39% | 31% |
| 100 | 50 | x4 | fit | 2.91 | 2.55 | 4.52 | 3.62 | 48% | 42% |
| 300 | 150 | x1 | 1 | 14.56 | 11.62 | 16.87 | 14.03 | 240% | 192% |
| 300 | 150 | x4 | 1 | 15.70 | 8.32 | 19.68 | 11.71 | 259% | 137% |
| 300 | 150 | x1 | fit | 14.56 | 4.54 | 17.39 | 8.72 | 240% | 75% |
| 300 | 150 | x4 | fit | 16.43 | 8.38 | 20.86 | 13.47 | 271% | 138% |
| 600 | 300 | x1 | 1 | 48.42 | 14.90 | 52.38 | 18.65 | 799% | 246% |
| 600 | 300 | x4 | 1 | 54.31 | 18.66 | 68.25 | 24.28 | 896% | 308% |
| 600 | 300 | x1 | fit | 46.12 | 15.69 | 51.78 | 19.83 | 761% | 259% |
| 600 | 300 | x4 | fit | 49.93 | 11.43 | 59.97 | 17.49 | 824% | 189% |

The machine was noisy during these runs (a second pair of runs gave 49 -> 15 ms
at `600 x 300` x1 but had multi-hundred-ms outliers in both), so read the
small rows with care. At `30 x 20` the difference above is within the noise:
the second pair gave 0.55 -> 0.68 and 0.81 -> 0.69 ms. Timing the targeting
alone with a throwaway `timeit` script (the towers and tanks of one tick, best
of 5, enemies along three path strips) separates it from the rest of the tick:

| enemies x towers | old scans | grids |
|---:|---:|---:|
| 10 x 20 | 0.05 ms | 0.10 ms |
| 30 x 20 | 0.11 ms | 0.11 ms |
| 100 x 50 | 0.82 ms | 0.33 ms |
| 300 x 150 | 7.1 ms | 1.5 ms |
| 600 x 300 | 28.8 ms | 5.0 ms |

So the grid costs about 0.05 ms more per tick at the smallest sizes (a fixed
cost of looking up the cells a tower's range covers), breaks even around
30 enemies, and wins from there on. `300 x 150` is still above the real-time
limit at x1 zoom 1; going further is the design decision described above.

## Frame time (issue #188)

Does the whole real frame fit the refresh interval (6.06 ms at 165 Hz)?
`scripts/benchmark_frame.py` times `Application._frame()` (input, update, draw, mouse,
present) in these scenes, at 1920x1080 and 1280x720, and prints the mean, the 99th percentile,
the mean of the slowest 1% of frames and the maximum:

- `menu`: the main menu over the demo battle
- `game`: a game in progress, nothing selected (30 enemies, 20 towers)
- `buy`: the same while placing a tower (grid overlay, range ring)
- `heavy`: a late wave (300 enemies, 150 towers at max level)
- `select`: the same with the whole map selected
- `full`, `full_out`: a heavy cannon on every build tile (1,229), 30 enemies that never die, x4;
  at zoom 1 and zoomed out to fit (see [A map full of towers](#a-map-full-of-towers-issue-303))
- `launchers`: as `full`, with level 3 missile launchers

```bash
SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_frame.py
SDL_AUDIODRIVER=dummy uv run python scripts/benchmark_frame.py --scenes heavy --sizes 1920x1080 --profile heavy
```

The default run takes about 5 minutes. Options: `--scenes`, `--sizes`, `--frames` (600),
`--warmup` (60), `--runs` (3: each row is its own Python process and the median run is
shown: each row is its own process so no row can affect another, and this PC is noisy), `--light` and
`--heavy` (enemies x towers), `--seed`, `--profile SCENE` (cProfile it in a separate run) and
`--real-display` (use the real video driver, to include presenting to a window; without it
the dummy driver never presents; each size must then be the screen's own, measured
fullscreen, or a window that fits the screen, or the run fails). The frame cap is off and the frame clock is pinned to one
tick per frame, so every measured frame is one simulation tick plus one draw, as at exactly
165 FPS. Saves go to a temporary folder and the script fails if the real `saves/` changed.
`tests/test_benchmark_frame.py` runs it at tiny counts. `--ceilings game=6,heavy=20` fails
the run if a scene's mean is above its ceiling (what `.github/workflows/perf.yml` uses).

### Results (2026-12-05, i7-13620H, 1920x1080, dummy driver, times in ms)

| scene | mean before | mean after | worst 1% before | worst 1% after |
|---|---:|---:|---:|---:|
| menu | 1.47 | 1.21 | 4.56 | 3.39 |
| game | 2.18 | 1.79 | 4.96 | 4.43 |
| buy | 2.72 | 2.37 | 5.66 | 5.15 |
| heavy | 17.32 | 9.57 | 32.55 | 20.34 |

The fix: `isinstance(enemy, ArmedEnemy)` (a runtime protocol, slow) was about 40% of the heavy
frame; `domain.protocols.is_armed()` caches the class-level part. See the
[devlog entry](devlog/2026-12-05-frame-time.md). The heavy scene is still over the budget:
it has about 10 times the enemies a real wave spawns, and the rest is the simulation's
targeting and drawing, which only a design change (tick rate, targeting less often) would cut.

### The same numbers at the true size (2026-12-27, #266)

Mean ms on the same i7-13620H, dummy driver, median of 3 runs of 300 frames, the code of
2026-12-05 (commit 2ed88c0) and of 2026-12-27 run alternately. The PC was slower that day than
in the table above, so compare only within this table:

| scene | 2026-12-05 code, 1024x768 | today's code, 1024x768 | 2026-12-05 code, 1920x1080 | today's code, 1920x1080 |
|---|---:|---:|---:|---:|
| menu | 2.20 | 2.61 | 8.07 | 5.65 |
| game | 3.24 | 2.14 | 4.80 | 4.86 |
| buy | 4.18 | 2.81 | 8.21 | 7.99 |
| heavy | 10.96 | 11.25 | 14.13 | 13.38 |

At the same size the two are within this PC's noise: the higher numbers come from the true size,
not from a slowdown.

### Per-frame work budgets and the CI frame-time job

Frame time is noisy, so two guards sit beside the benchmark:

- `tests/test_frame_work.py` (normal test suite, so in the required game-logic job) counts the
  costly calls of a steady game frame and a steady buy-mode frame with `sys.monitoring`: no
  `Font(...)`, `SysFont` or `Font.render`, no runtime-Protocol `isinstance`, at most 0.5
  `Surface(...)` per frame and 3.5 `transform.rotate` per frame (measured 0.2 and 2.7), and no
  `transform.scale`. The counts that can't be zero are explained next to their budgets in the
  test. To change a budget, measure first: the test file's docstring says how.
- `.github/workflows/perf.yml` runs the benchmark on a GitHub runner after each push to main and
  on demand (Actions > Frame time > Run workflow), prints the table in the job summary and fails
  above a loose mean ceiling per scene (about 3x the median of five runner runs at 1920x1080 on
  2026-12-27, mean ms: menu 3.18, game 2.46, buy 4.06, heavy 8.67; on 2026-12-31: full 12.45,
  full_out 12.78). It is not a required check and
  not in `ci.yml`.

After the second round (2026-12-05, same machine, 1920x1080, mean / worst 1%, ms):
menu 1.19 / 4.98, game 1.86 / 4.53, buy 2.22 / 5.07, heavy 8.97 / 19.88. Is the game leaking, or
is a second `Game()` slower? No: see the devlog entry.

## A map full of towers (issue #303)

A player filled the whole map with upgraded heavy cannons and the game ran at about 15 FPS, in
slow motion. Two loads stand for it: a copy of that run (wave 50, x4, 1,292 level 2 cannons of
which 132 are wrecks, 9 enemies when measured; the save is not in the repo) and the `full` and
`full_out` scenes of `scripts/benchmark_frame.py`, which are heavier (30 enemies along the whole
path keep about 450 cannons aiming on every tick).

### Before / after (2026-12-31, 1920x1080, dummy driver)

"Before" is main at 26a649d. Before and after ran alternately, three runs each; the median is
shown. FPS is `fps_max()` of `scripts/benchmark_load.py`, from the mean tick and draw. This PC
(i7-13620H) was up to twice as slow in some minutes as in others, so compare within a table only.

The player's run, 600 ticks and draws after 2,500 ticks of warm-up, times in ms:

| zoom | | tick mean | tick p95 | draw mean | draw p95 | sim load | FPS |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | before | 7.78 | 12.99 | 13.01 | 25.43 | 128% | slow-mo |
| 1 | after | 2.44 | 4.77 | 6.65 | 13.27 | 40% | 90 |
| fit | before | 7.94 | 14.82 | 23.66 | 43.05 | 131% | slow-mo |
| fit | after | 2.53 | 4.77 | 8.43 | 18.33 | 42% | 68 |

The three runs after gave 70, 90 and 95 FPS at zoom 1 and 64, 68 and 75 at fit. In a quieter
minute single runs gave tick 4.77 and draw 7.98 before (27 FPS) and 1.34 and 3.83 after (165, the
cap) at zoom 1; 4.94 and 12.87 before (14 FPS) and 1.34 and 4.50 after (165) at fit. With p95 times
in every frame, the pessimistic bound, it stays under 60 FPS in the slow minutes.

The benchmark's scenes, one tick and one draw per frame, 300 frames, ms:

| scene | mean before | mean after | worst 1% before | worst 1% after |
|---|---:|---:|---:|---:|
| menu | 5.18 | 5.17 | 14.04 | 15.11 |
| game | 3.48 | 3.59 | 10.50 | 10.27 |
| heavy | 11.45 | 11.92 | 29.25 | 44.50 |
| full | 25.45 | 14.17 | 66.50 | 35.29 |
| full_out | 30.04 | 15.05 | 70.80 | 34.60 |

The first three are within the noise (in quieter runs of 200 frames `heavy` gave 7.55 and 7.56
before, 7.27 and 7.28 after).

### What changed

- **Targeting.** Once more towers with one range have asked in a tick than there are cells with
  enemies, `EnemyGrid` notes for each cell which of those are in reach. A tower with none nearby
  is then answered by one lookup instead of about 36.
- **Turrets.** A barrel resting on its aim is not turned again.
- **Kept between ticks.** The tanks' `TowerGrid` and the set of blocked tiles are built again only
  when the list holds other towers.
- **Drawing.** `ui/tower_painter.py` skips towers out of view, scales a sprite once per zoom and
  hands the sprites to pygame in one call per run of plain towers. The order is unchanged
  (since #305: all platforms, then all turrets, then the shots' smoke and the shots).
- **HP bars.** Towers at full HP are passed over before the bar's code is called.

Memory: the scaled sprites are bounded at 32 MiB per battle (measured with cannons turned every
way: 1.8 MiB at fit, 4.6 at zoom 1, 18.3 at zoom 2), and dropped when the zoom changes.

### How it was checked

`tests/test_targeting.py` compares the grids with the old scans, also for a crowded battle tick by
tick, and `tests/test_tower_painter.py` compares pictures byte by byte at eight zooms. Besides,
3,000 ticks of the player's run with towers sold, upgraded and repaired on the way gave the same
state on every tick, the same 917 frames at seven zooms and the same save before and after.
