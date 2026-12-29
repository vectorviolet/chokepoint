# Arrows show the enemies' way before the first round
<!-- index | refs: #285, PR #288 | area: UI, feedback -->

**Date:** 2026-12-28 · **Area:** UI, feedback · **Issues:** [#285](https://github.com/vectorviolet/chokepoint/issues/285) · **PR:** [#288](https://github.com/vectorviolet/chokepoint/pull/288)

## Context

In a new game nothing said where the enemies come from or where they go. The owner asked for arrows
moving along the path before the first round.

<img src="img/path-arrows.gif" width="900">

## Decision

- A group of 8 arrows travels the whole path at 700 world px per second (about 15 s on this map),
  turning through the corners; 3 seconds later it sets out again. The pause is the owner's call.
- A ring pulses on the ground where the group leaves the entrance and another where it reaches the
  exit, once per run (the owner's call). No icon or text. A path that starts or ends outside the map
  is ringed at its first and last points on the map.
- It stops for good when the first round starts. Nothing is saved for it: a run whose first round
  hasn't started is one whose wave manager has no wave yet, so a loaded run is right by itself.
- On the ground: under towers, effects, the placement grid and the HUD. It keeps running while a
  tower is being placed. Not in the menu demo.
- With Reduce flashing on the rings are left out; the arrows stay.
- It reads `Tilemap.routes`, the polylines the enemies walk, with one stream per route, so several
  routes (#17) need no change here.

<img src="img/path-arrows-ends.png" width="900">

## The arrows' look

They are the air strike's aiming arrows (#16), now drawn by one function (`ui/arrows.py`), so both
read as "this way". The strike's arrows lie on a white band; these lie on the bare road, which is
brown, gray or cream. Plain white (left) nearly disappears on cream, so these have a thin dark edge
(right). The strike's aim is unchanged. Claude's call, as are the group's size and speed.

<img src="img/path-arrows-edge.png" width="900">

## Result

Drawing the arrows and rings takes about 0.05 ms a frame on average (p99 under 0.25 ms) at
1920x1080, headless, at zoom 0.5, 1 and 2. Arrows are kept turned in 5 degree steps and rings per
step of their pulse, both redrawn only after a zoom change. Once the first round has started the
cost is one check.
