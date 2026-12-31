# Enemy planes that only guns and missiles can hit
<!-- index | refs: #19, PR #PRNUM | area: Gameplay, balance -->

**Date:** 2026-12-31 · **Area:** Gameplay, balance · **Issue:** [#19](https://github.com/vectorviolet/chokepoint/issues/19) · **PR:** [#PRNUM](https://github.com/vectorviolet/chokepoint/pull/PRNUM)

## Context

Every enemy walked the same road, so a good spot beside it was good against all of them, and heavy
cannons alone cleared 30 waves in the simulator without losing a life. The issue asked for flying
enemies. The asset pack has only two plane pictures, the green and the gray one, and the player's air
strike used both.

![Mock-up: the flight line in red, the road in white](img/19-flight-line.png)

*Mock-up. Planes fly the red line: 2,021 px against 9,785 px of road, and mostly far from it. Of the 456
build tiles from which a level 1 launcher reaches the road, 45 also reach the line.*

## Options

| Option | Verdict |
|---|---|
| Planes fly along the road | Not chosen: the towers beside the road would reach them too, so no new place to defend |
| Missile launchers hit nothing but planes | Not chosen: one tower type fewer against walking enemies |
| A plane that gets through costs 2 lives | Rejected: builds without launchers on the line were lost in wave 18, before a player could react |
| Straight across the map; guns at half damage, missiles in full, cannons and the air strike not at all | **Chosen** |

## Decision

The owner's, from the proposal in the issue:

- **The enemy** is the gray plane with its shadow: 70 HP (+25% per wave), 1.2 px per tick, $12, 1 life.
  It never shoots. The air strike flies the green plane at every Bombs level, so gray means enemy.
- **When:** two in wave 16, one more every second wave, spread evenly through the wave's second half.
- **Who hits it:** guns for half damage (at least 1), missile launchers in full. Cannons ignore planes
  completely, and the air strike's bombs do nothing to them.
- **The route is shown before:** red arrows fly the line from the start of wave 15 until the first plane.

![The red arrows in wave 15](img/19-arrows.png)

- **The buy tooltips** say which towers hit planes.

![The three tooltips in English and Turkish](img/19-tooltips.png)

Chosen while building it:

- **In the config.** Each tower has an `air_share` in `config/towers.yaml` (1 in full, 0 = can't target
  planes), and the planes' waves are one `planes` entry in `config/waves.yaml`. They come on top of a
  wave's own groups.
- **The arrows are in the air.** The first round's arrows lie on the road, under the towers. A flight
  line crosses build tiles, so there the towers would hide them.
- **Layers.** Enemy planes are drawn over the towers, the explosions and the arrows, all their shadows
  first; the player's planes fly over them. A hit's spark is drawn over the plane.
- **One grid for all cannons.** While a plane is in the air, the cannons share one per-tick grid of the
  ground enemies. Without planes nothing is built.

## Result

![Launchers beside the flight line shooting planes down](img/19-planes.gif)

Simulated runs of 30 waves, seeds 70, 71 and 72:

| Build | Proposal (prototype, one seed) | The finished game |
|---|---|---|
| Cannons only | lost in wave 19 | lost in wave 19, all seeds |
| Mixed, no launcher on the line | lost in wave 19 | lost in wave 19, all seeds |
| Mixed, launchers added on the line | survives, 9 of 10 lives | survives: 9, 9 and 1 lives |

Without planes the third build is lost in wave 28 (seed 70, as in the proposal) or 29 (72), or keeps all
its lives (71).

The 1 is one boss tank that got through in wave 30 (8 lives); no build lost more than one life to planes
once it had launchers on the line. Cannons with launchers added from wave 15 on lost no life at all: the
builds and more numbers are in [BALANCE.md](../BALANCE.md#enemy-planes-2026-12-31).
