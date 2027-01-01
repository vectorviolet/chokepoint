# Enemy planes that only guns and missiles can hit
<!-- index | refs: #19, PR #307 | area: Gameplay, balance -->

**Date:** 2026-12-31 · **Area:** Gameplay, balance · **Issue:** [#19](https://github.com/vectorviolet/chokepoint/issues/19) · **PR:** [#307](https://github.com/vectorviolet/chokepoint/pull/307)

## Context

Every enemy walked the same road, so a good spot beside it was good against all of them, and heavy
cannons alone cleared 30 waves in the simulator without losing a life. The issue asked for flying
enemies. The asset pack has only two plane pictures, the green and the gray one, and the player's air
strike used both.

![Mock-up: the flight line in red, the road in white](img/19-flight-line.png)

*The first mock-up, with the line from the road's entrance to its exit. Planes fly the red line: 2,021 px against 9,785 px of road, and mostly far from it. Of the 456
build tiles from which a level 1 launcher reaches the road, 45 also reach the line.*

## Options

| Option | Verdict |
|---|---|
| Planes fly along the road | Not chosen: the towers beside the road would reach them too, so no new place to defend |
| Missile launchers hit nothing but planes | Not chosen: one tower type fewer against walking enemies |
| A plane that gets through costs 2 lives | Rejected: builds without launchers on the line were lost in wave 18, before a player could react |
| The line from the road's entrance to its exit, in every run | Built first, then replaced: the line need not follow the road's ends |
| A new line every wave | Rejected: launchers can't move |
| A random line with no least length | Rejected: a short one is needlessly hard |
| One random line per run, at least 2,000 px long | **Chosen** |
| Guns at half damage, missiles in full, cannons and the air strike not at all | **Chosen** |

## Decision

The owner's, from the proposal in the issue:

- **The enemy** is the gray plane with its shadow: 70 HP (+25% per wave), 1.2 px per tick, $12, 1 life.
  It never shoots. The air strike flies the green plane at every Bombs level, so gray means enemy.
- **When:** two in wave 16, one more every second wave, spread evenly through the wave's second half.
- **Who hits it:** guns for half damage (at least 1), missile launchers in full. Cannons ignore planes
  completely, and the air strike's bombs do nothing to them.
- **The line** is drawn at random when a run starts and stays for the whole run: level, upright or angled,
  either way along it, from one edge of the map to another, at least 2,000 px (`min_line` in
  `config/waves.yaml`). It need not start or end where the road does. What matters is that it isn't
  short, which would be needlessly hard.
- **The route is shown before:** red arrows fly the run's line from the start of wave 15 until the first plane.

![The red arrows in wave 15](img/19-arrows.png)

![Four runs, four lines](img/19-random-lines.png)

*Four runs on the whole map. The thin lines are only for the picture; the game shows the arrows.*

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
- **Drawing a line.** A random angle in steps of 5 degrees, so level and upright lines come up, through a
  random place at least a tile from the edges. Lines under the minimum are drawn again.
- **Beyond the edge.** Planes start and end far enough outside that neither they nor their shadows pop up,
  and cost the life once they have crossed. Out there no tower aims at them
  and no click picks them. The line is saved with the run
  ([ADR 0017](../decisions/0017-the-planes-line-in-the-save.md)).
- **One grid for all cannons.** While a plane is in the air, the cannons share one per-tick grid of the
  ground enemies. Without planes nothing is built.

## Result

![Launchers shooting planes down on three different lines](img/19-planes.gif)

1,000 random lines: 2,007 to 3,641 px long (median 2,656), and 98 to 150 in each of eight directions. A level 1
launcher reaches the line from at least 116 of the 1,229 free tiles (median 178). From 77 of those
(median) it reaches the road too; 4 of the 1,000 lines have fewer than 20 such tiles.

Simulated runs to wave 26 on 12 random lines (seeds 70 to 81):

| Build | Result |
|---|---|
| Mixed, launchers added on the line | survives on all 12 with 10 lives |
| Cannons, launchers added on the line | survives on all 12 with 9 or 10 lives |
| Mixed, launchers only along the road | survives on 5 with 3 to 10 lives, lost on 7 in waves 19 to 26 |

So the line now decides how much a build without launchers on it suffers. On the first version's line, from
the entrance to the exit, such a build was lost in wave 19 every time. The runs are in
[BALANCE.md](../BALANCE.md#enemy-planes-2026-12-31).
