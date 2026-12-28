# The plane becomes the air strike, a skill with upgrades
<!-- index | refs: #16, #281, PR #283 | area: Gameplay, UI -->

**Date:** 2026-12-28 · **Area:** Gameplay, UI · **Issues:** [#16](https://github.com/vectorviolet/chokepoint/issues/16), [#281](https://github.com/vectorviolet/chokepoint/issues/281) · **PR:** [#283](https://github.com/vectorviolet/chokepoint/pull/283)

## Context

A plane was bought for every flight, placed on a tile like a tower, and flew right from there. #16
asked for a choice of direction. The owner changed the design instead: the plane is a skill with a
cooldown, its planes start at the edge of the map, and the player decides only the line. That makes
it a timed event that needs attention, and leaves room for more skills.

## Options

Three layouts for the skill's button and its upgrades:

<table>
<tr>
<td><img src="img/16-layout-a.png" width="280"><br>A</td>
<td><img src="img/16-layout-b.png" width="280"><br>B: a round button in the corner, its panel above it.</td>
<td><img src="img/16-layout-c.png" width="280"><br>C</td>
</tr>
</table>

The round button's look, tried after the later plane, which is green, turned out hard to see on a
green button even with a white rim around it (the mockup, with the button as it was in the top row):

<img src="img/16-button-look.png" width="640">

For the upgrades: linear tracks, a choice between branches, or upgrades that outlast a run.

## Decision

The owner decided on 2026-12-28:

- **Layout B.** A wasn't liked; C suits a keyboard shortcut, but B feels more like a skill and is
  better anyway.
- **Linear tracks** for now: Bombs, Squadron, Cooldown.
- Unlock once per run for coins, then free on a cooldown that runs on game time.
- The line turns with the mouse wheel in 15 degree steps, with no finer steps.
- The button hides with Tab and with "Hide tower panel while placing", like the rest of the HUD.

After trying it, the same day:

- **The strike is aimed at a tile,** marked as tower placement marks one; the direction is still
  chosen with the wheel. Aiming at any free point was rejected: it didn't feel in harmony with
  placing towers.
- **More Squadron levels, with a stronger feeling of improvement:** planes fly close together, in
  shapes, and the late levels hit the same ground twice. Three levels spread widely apart were
  rejected: they only made the line wider.
- **The arrows move,** from the start of the route to its end.
- **The button shows the plane the player has,** as the old buy button did.
- **The bigger plane arrives at Bombs level 3** instead of 4; level 4 is the same plane, slightly
  larger. A look only. So that each level is still larger than the one before without the planes
  of a squadron touching, the sizes are 85, 90, 95 and 100% of the picture (Claude's choice).
- **The button is dark and its ring tells the state (B):** green when ready, yellow while aiming;
  locked stays gray with its price. While it cools down, the ring fills in green clockwise from the
  top and the plane is dimmed behind the seconds, since a dark sweep barely shows on a dark button.
  Rejected: the green button with a rimmed plane (it didn't look good), a dark button with a light
  ring (A) and a sky blue one (C).

Choices made by Claude while building it, for review:

- Planes fly at one speed at every level. The old level 2 flew at half speed, so it dropped twice
  as many bombs on the same ground; the top Bombs level keeps its radius, damage and picture, not
  its speed.
- The formations: 1 plane, 2 abreast, a triangle of 3, a V of 5, two triangles (6), two Vs (10).
- The Squadron prices are proposals from simulation (see Result). The other numbers were approved
  by the owner.
- While aiming with "Hide tower panel while placing" off, the level, lives, info and control panels
  still hide, as they did while a plane was being placed.
- Kills and money earned are totals of the skill, shown on any plane's info panel.

## Result

<table>
<tr>
<td><img src="img/16-locked.png" width="420"><br>Locked.</td>
<td><img src="img/16-ready.png" width="420"><br>Ready.</td>
</tr>
<tr>
<td><img src="img/16-aim-1.png" width="420"><br>Aiming at a tile: level 1.</td>
<td><img src="img/16-aim-3.png" width="420"><br>Level 3, a triangle.</td>
</tr>
<tr>
<td><img src="img/16-aim-4.png" width="420"><br>Level 4, a V.</td>
<td><img src="img/16-aim-6.png" width="420"><br>Level 6, two Vs.</td>
</tr>
<tr>
<td><img src="img/16-cooling.png" width="420"><br>Cooling down.</td>
<td><img src="img/16-panel.png" width="420"><br>The upgrade panel.</td>
</tr>
</table>

<img src="img/16-strike.gif" width="640">

The starting numbers are in `config/skills.yaml`. One launch over a path full of enemies, at the
top Bombs level, does 13,400 damage with one plane and 25,800, 40,200, 64,000, 79,800 and 126,600
at the next five Squadron levels. In simulated runs the top formation takes about 36 to 46% of all
damage and adds two or three waves ([balance](../BALANCE.md#the-air-strike-2026-12-28)).

## Revisit if

- A playtest finds the strike too weak or too strong, or the wheel's steps too coarse.
- A second skill needs a layout of its own.
