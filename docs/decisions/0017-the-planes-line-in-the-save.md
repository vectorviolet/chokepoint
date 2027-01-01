# 0017. The enemy planes' line is the run's, and every save holds it
<!-- index | refs: #19, PR #307 -->

- **Status:** Accepted
- **Date:** 2027-01-01
- **Issues / PRs:** [#19](https://github.com/vectorviolet/chokepoint/issues/19), [PR #307](https://github.com/vectorviolet/chokepoint/pull/307)

## Context

Enemy planes fly one line across the map, drawn at random when a run starts. Players build launchers
along it, so Continue must bring back the same line, with planes on their way. Saves from before it
must still load.

## Decision

- The line is part of the run's state (`GameState.flight_line`), not of the map, which all runs share.
- Every save gets the top-level key `flight_line`, behind `wave_manager`: its two ends on the map's
  edge, `[[x, y], [x, y]]` in world px, in flight direction. It is written from the first wave on, before
  any plane, so loading never draws another line. This is a deliberate format change.
- A plane is saved as any enemy. The part of its way outside the map follows from the line.
- A save without the key gets a random line on load, which the next save keeps.
- A broken line (not two points, off this map's edge, hardly any length) is replaced the same way, with
  a warning. It never stops the load. Planes on their way then make for the new line's end.
- A line shorter than today's `min_line` still loads: a run keeps its line if the number changes.

## Consequences

- An older version ignores the key.
- If the map's size changes, old lines no longer end on its edge and are replaced.

## Alternatives considered

- **Saving a seed instead of the line:** any change to how lines are drawn would move the line of every
  saved run.
- **Writing the key only once planes are near:** the line would change with each Continue until then.
