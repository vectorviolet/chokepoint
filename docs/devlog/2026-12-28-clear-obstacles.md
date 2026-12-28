# Clear obstacles for money
<!-- index | refs: #20, PR #PRNUM | area: Gameplay, UI -->

**Date:** 2026-12-28 · **Area:** Gameplay, UI · **Issue:** [#20](https://github.com/vectorviolet/chokepoint/issues/20) · **PR:** [#PRNUM](https://github.com/vectorviolet/chokepoint/pull/PRNUM)

## Context

The map's 63 bushes, plants and rocks block their tiles since
[map obstacles](2026-11-07-map-obstacles.md). #20 makes them something to spend money on.

## Decision

The owner, on 2026-12-28:

- All 63 obstacles of the current map can be cleared. The map doesn't change; obstacles on the best
  spots are a topic for the new maps ([#17](https://github.com/vectorviolet/chokepoint/issues/17)).
- Price: 50 for bushes and plants, 100 for rocks.
- A click selects an obstacle and opens a small panel where the tower info panel goes, with a Clear
  button and its price. Not enough money: gray button, red price, denied sound and money flash, as
  the upgrade button does.
- A dust puff, and the tile can be built on. No undo and no refund.
- Cleared tiles are saved with the run, old saves still load, and a new run has every obstacle
  again.

Choices made by Claude while building it, for review:

- The kinds, by the tileset picture: bush (the big, small and round bushes, gids 131, 132, 134),
  plant (the three leaves and the star, 133, 135), rock (136 to 138). Kinds and prices are in
  `config/obstacles.yaml`.
- The panel names the kind (Bush, Plant, Rock; Çalı, Bitki, Kaya) over a Clear button with text and
  price. No icon: none of the game's icons means "remove" (the wrench is repair, the money bag
  sell).
- The click order is planes, enemies, towers, obstacles. The whole tile picks the obstacle.
- The thud and dust are those of placing a tower.
- The save names an obstacle by its map object id ([ADR 0014](../decisions/0014-cleared-obstacles-in-the-save.md)).
- The map is baked again once per clear, not per frame: about 10 ms, and about 50 ms more at 2x
  zoom (on the development PC).
- The menu demo keeps every obstacle: it has its own cleared state.

## Result

<table>
<tr>
<td><img src="img/20-selected.png" width="400"><br>A selected rock and its panel.</td>
<td><img src="img/20-short.png" width="400"><br>Not enough money.</td>
</tr>
</table>

<img src="img/20-cleared.png" width="400">

A tower on the freed tile.

## Rejected alternatives

- **Saving tile positions** instead of object ids: see ADR 0014.
- **Drawing the obstacles every frame** instead of baking them into the map: 63 extra blits each
  frame for something that changes a few times in a run.
