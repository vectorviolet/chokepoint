# 0014. Cleared obstacles are saved by their map object id
<!-- index | refs: #20, PR #PRNUM -->

- **Status:** Accepted
- **Date:** 2026-12-28
- **Issues / PRs:** [#20](https://github.com/vectorviolet/chokepoint/issues/20), [PR #PRNUM](https://github.com/vectorviolet/chokepoint/pull/PRNUM)

## Context

An obstacle can be cleared for money (#20), and the run must keep that across Continue. The save
needs a name for an obstacle that stays right when the map is edited later, and old saves must
still load.

## Decision

- A save gets the top-level key `cleared_obstacles`, a sorted list of numbers, and **only when
  something is cleared**, as `shots` does ([ADR 0013](0013-shots-in-flight-in-the-save.md)). Other
  saves are written as before, byte for byte.
- Each number is the obstacle's **Tiled object id**. Tiled gives every new object the map's next id
  and doesn't reuse one, and moving or reordering an object keeps it.
- On load every obstacle comes back first, then the listed ones are cleared, **before** the towers
  are restored: a tower on a cell the map blocks is refunded and removed.
- An entry that names no clearable obstacle of the map is skipped with a warning. It never stops
  the load.

## Consequences

- An obstacle moved in the map stays cleared, at its new place. A tower built on its old tile then
  stands on open ground.
- An obstacle deleted and drawn again has a new id: it stands again in an old save, and a tower on
  its tile is refunded in full.
- Older versions ignore the key, so there the obstacles are back and a tower on a cleared tile is
  refunded.

## Alternatives considered

- **The tile (row, column):** needs no id, but one nudge of the art in the map loses the match, and
  an obstacle over several tiles has several names.
- **The place in the object list:** changes when any object is added or removed.
