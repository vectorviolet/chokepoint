# 0015. The air strike is saved as its own entry, beside the old plane keys
<!-- index | refs: #16, #281, PR #283 -->

- **Status:** Accepted
- **Date:** 2026-12-28
- **Issues / PRs:** [#16](https://github.com/vectorviolet/chokepoint/issues/16), [#281](https://github.com/vectorviolet/chokepoint/issues/281), [PR #283](https://github.com/vectorviolet/chokepoint/pull/283)

## Context

The plane stopped being a bought tower and became a skill with a cooldown and three upgrade tracks.
A run must keep the skill's state and the strikes in flight across Continue, and saves from
released versions, which hold planes and a one-time plane upgrade, must still load.

## Decision

- A save gets the top-level key `air_strike` (unlocked, the three levels, the cooldown left and
  its full length, the aimed angle, kills and money earned), and **only when the run has something
  of the skill's to keep**. Other saves are written as before.
- A strike's planes stay entries of `towers` (type 4), so their bombs and the shot save keep
  working. A formation is not saved: each plane's position is. A plane adds `angle` when it isn't 0 and `since_bomb_ms` once it has timed a bomb.
- The old keys stay, with their old meaning: `game_state.plane_level` and a plane's `level` are 2
  at the top Bombs level and 1 otherwise. The loaded level comes from `air_strike`.
- A save without `air_strike` and with `plane_level` 2 loads as unlocked with Bombs at the top
  level. Any other old save loads locked. Planes in flight finish their flight either way.
- A broken value takes its default with a warning; it never stops the load.

## Consequences

- An older version opening a new save keeps running: it ignores `air_strike`, and flies a strike's
  planes to the right.
- `plane_level` is written although nothing reads it beyond the migration.

## Alternatives considered

- **Raising `plane_level` to the Bombs level (1 to 4):** an older version has two levels and would
  fail on 3 or 4.
- **Saving strikes apart from `towers`:** a second path for planes and their bombs, for no gain.
