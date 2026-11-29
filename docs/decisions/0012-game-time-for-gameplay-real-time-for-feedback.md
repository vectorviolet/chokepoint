# 0012. Game time for gameplay, real time for feedback
<!-- index | refs: #215, PR #216 -->

- **Status:** Accepted
- **Date:** 2026-11-29
- **Issues / PRs:** [#215](https://github.com/vectorviolet/chokepoint/issues/215), [PR #216](https://github.com/vectorviolet/chokepoint/pull/216)

## Context

The game has two clocks: game time (`GameState.time_ms`, advanced by `TICK_MS * speed` per
simulation tick, so it freezes on pause and runs 2x/4x at x2/x4) and real time (`frame_ms`, the
time since the last frame). Each visual effect was added with its own choice, and they disagreed:
every effect ran on real time except the floating "+$N" over a kill, which ran on game time. At x4
it hurried, and a pause right after a kill froze it mid-air.

## Decision

- Anything that changes the outcome of the game runs on game time: enemy, shot and bomb movement,
  towers, spawn intervals, reloads, wave timing.
- Anything that is only visual or audio feedback runs on real time (`frame_ms`): hit flash and
  sparks, death explosions and decals, bomb impacts, place/sell effects, the life-lost pulse, the
  HUD slide, and the kill coins and "+$N" text. It plays out while the game is paused and isn't
  hurried by x2/x4. An effect that lives in the world is still drawn through the camera, so it
  follows scroll and zoom.
- The "+$N" text was the one exception until #215 (owner decision, 2026-11-29).

## Consequences

- A new effect takes `frame_ms` in its `update()` and keeps its own clock or `elapsed_ms`;
  gameplay code never reads `frame_ms` or the wall clock.
- The sound and the picture of an event no longer depend on the speed setting, so the only thing
  x4 changes is how fast the rules advance.
- Tests drive effects with `frame_ms` only; `tests/test_kill_feedback.py` checks that the text
  keeps aging while game time stands still and has the same life at x4.

## Alternatives considered

- **Everything on game time.** Also consistent, but at x4 feedback flashes by too fast to read, and
  pausing right after an event leaves half-played effects frozen on screen.
- **A choice per effect.** What produced the inconsistency in the first place.
