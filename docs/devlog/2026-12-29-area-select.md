# Select an area and act on everything in it
<!-- index | refs: #294, #140, PR #298, PR #300 | area: Controls, UI design -->

**Date:** 2026-12-29 · **Area:** Controls, UI design · **Issue:** [#294](https://github.com/vectorviolet/chokepoint/issues/294) · **PRs:** [#298](https://github.com/vectorviolet/chokepoint/pull/298) (mockups), [#300](https://github.com/vectorviolet/chokepoint/pull/300)

**Status: built.** The owner chose option B and settled the details below, from mockups
([#298](https://github.com/vectorviolet/chokepoint/pull/298)). [What was built](#what-was-built) has
the real screenshots and what differs from the mockups.

## Context

Play-testing 1.3.0, the owner found placing and managing many towers one by one boring, and
suggested holding the left mouse button to select an area, then upgrading, repairing or buying
everything in it at once. While the mockups were drawn, the owner added Ctrl+A to select the whole
map, Clear all and Sell all.

The pictures down to "Not enough money" are mockups, drawn over real captures of a staged round 15. The counts and prices are computed from the
scene with the game's own prices and shares (repair 50%, selling 70%, selling a wreck 30%). The box
holds 9 standing towers (6 can be upgraded), 3 wrecks, 5 obstacles (3 plants, 2 rocks) and 15 free
tiles. Texts are in English only.

## The box

<img src="img/294-drag.png" width="640">

- The box snaps to whole tiles, so it is always clear what is in it. The outline is the game's
  yellow with a thin dark edge on both sides, because yellow alone vanishes on sand.
- Towers get a yellow outline, wrecks also a red wrench badge, clearable obstacles a dark bin badge,
  free tiles a light square. The road stays unmarked.
- A label over the box counts what is in it while dragging.
- A press and release without moving is still a plain click.

## Options: where the actions go

Both options show the same menu. Each action shows how many towers it affects and its total price
(Sell all: the refund) before the click. Pointing at one marks on the map what it would change. Sell
all stands apart under a line, in red.

<table>
<tr>
<td><img src="img/294-option-a.png" width="400"><br>A: a small menu beside the area.</td>
<td><img src="img/294-option-b.png" width="400"><br>B: the tower info panel's place on the left.</td>
</tr>
<tr>
<td><img src="img/294-select-all-a.png" width="400"><br>A after Ctrl+A: there is no box, so the menu opens at the mouse pointer.</td>
<td><img src="img/294-select-all-b.png" width="400"><br>B after Ctrl+A: the same place as always.</td>
</tr>
</table>

| | A: beside the area | B: the tower info panel's place |
|---|---|---|
| Mouse travel | Short: the drag usually ends next to it | Longer, but E, R and X act without moving |
| Covers | The road and towers beside the box | The map's left edge, more of it than a selected tower's panel does today (348 x 608 px against 272 x 336) |
| Place | Has to flip sides near an edge or the HUD, and follow the camera and zoom | Always the same |
| Ctrl+A | Needs a second rule (at the pointer) | Nothing special |
| Consistency | A second place for tower actions | One tower or many: same place, same keys |

The menu at full size, in B's place: enough money, not enough money, and after Ctrl+A.

<img src="img/294-menu-full-size.png" width="760">

## Buying on every free tile

<table>
<tr>
<td><img src="img/294-buy.png" width="400"><br>The three towers are in the menu, each with its total. Pointing at one shows where they would stand. Obstacles are skipped.</td>
<td><img src="img/294-fill.png" width="400"><br>With a tower already picked, the drag fills the area on release, without the menu. The label shows the count and price.</td>
</tr>
</table>

## Selling everything

<img src="img/294-sell.png" width="640">

Sell all asks first, with the count, the refund and Cancel focused. It looks like the "Reset to
default?" question.

## Not enough money

<table>
<tr>
<td><img src="img/294-short.png" width="400"><br>With 1400 $: "3 of 6 towers" for 1020 $, all of them 2780 $. The badges are green on the three it covers and gray on the rest.</td>
<td><img src="img/294-short-buy.png" width="400"><br>5 of 15 cannons: the preview shows which tiles get one.</td>
</tr>
</table>

The large price is always what the click takes. An action whose cheapest item costs too much is
gray, and is refused with the sound and money flash used today.

## Decision

Decided by the owner on 2026-12-29:

- **The menu goes in the tower info panel's place (option B).** The selected area can be the whole
  screen, which leaves no place beside it for option A, and a fixed position is easier to react to.
- **Ctrl+A selects towers and wrecks only**, not free tiles or obstacles, so its menu has no Clear all
  and no buying part.
- **The HUD's Repair all button and the R key both stay**, and always do the same thing: repair the
  wrecks in the selection, or every wreck when nothing is selected. In the pictures the price under
  the button follows the selection (270 $ with the box, 570 $ for the whole map).
- **Clear all is in the area menu:** it pays to clear the bushes, plants and rocks in the box, at the
  prices in `config/obstacles.yaml` (350 $ here).
- **Sell all is in the menu and asks before selling:** it sells the towers and wrecks in the
  selection. It is the only action that can ruin a defense in one click.
- **Not enough money:** an action does as many as the money covers, cheapest first, as Repair all does
  now, and shows "3 of 6 towers" before the click.
- **Upgrade all goes up one level per click.** The price stays predictable (2780 $ here, 4580 $ to the
  top), and another click goes one further.
- **Dragging with a tower already picked fills the box directly**, without the menu. A right click
  before the release cancels it.
- **The area stays selected after an action.** After Clear all the cleared tiles then count as free,
  so buying covers 20 tiles here.
- **E, R and X act on the whole selection** (X asks first), as shown in the menu. 1 to 3 keep picking
  a tower for placement as now and don't buy for the area: one key press could spend all the money.

The last five points, and leaving obstacles out of Ctrl+A, were recommended by Claude and approved by
the owner.

**To confirm at the play-test (a proposal by Claude, not put to the owner yet):** towers of one type
all cost the same, so with too little money for every free tile they are bought row by row from the
corner where the drag began.

## Rejected alternatives

- **Option A, the menu beside the area:** the area can be the whole screen, and then there is no
  place beside it. Its position would also change with every selection.
- **Removing both the Repair all button and R**, since Ctrl+A could replace them: every repair would
  take Ctrl+A or a box and then a click, in the middle of a fight.
- **Removing only the button and keeping R:** the owner pointed out that it takes a function away
  from the mouse.
- **Ctrl+A including free tiles:** "buy on every free tile" would then cover the whole map.
- **1 to 3 buying for the whole area:** one key press could spend all the money.
- **Upgrade all straight to the top level:** a much larger price for one click.

## What was built

<table>
<tr>
<td><img src="img/294-built-drag.png" width="400"><br>Dragging: the box, its marks and the label.</td>
<td><img src="img/294-built-menu.png" width="400"><br>The menu, pointing at Upgrade all: the green badges are the towers it upgrades.</td>
</tr>
<tr>
<td><img src="img/294-built-short.png" width="400"><br>With 700 $: "1 of 4 towers", the other three gray.</td>
<td><img src="img/294-built-buy.png" width="400"><br>Pointing at the homing missile: 16 of the 24 free tiles get one.</td>
</tr>
<tr>
<td><img src="img/294-built-fill.png" width="400"><br>With a rapid gun already picked, the drag fills the box on release.</td>
<td><img src="img/294-built-sell.png" width="400"><br>The question before Sell all.</td>
</tr>
<tr>
<td><img src="img/294-built-select-all.png" width="400"><br>After Ctrl+A, with nothing affordable: gray, the price of the cheapest one in red.</td>
<td><img src="img/294-built-tr.png" width="400"><br>In Turkish at UI scale 125%.</td>
</tr>
</table>

Different from the mockups:

- The box has no yellow tint: it would be a blit as large as the box, which can be the whole screen,
  in every frame. Its outline runs around the tiles instead of over their edges.
- Pointing at an action shows only that action's badges; the mockups kept the wrench and bin badges
  of the others.
- Free tiles have a lighter square without a dark edge.
- When nothing is affordable, the large price is the cheapest item's, in red (the mockups didn't show
  this case).

Filled in while building (Claude's choices, to confirm at the play-test):

- **When a press becomes a box:** once the pointer has moved more than 12 px in a press longer than
  200 ms, or more than 80 px at once. Anything less is a plain click. The right button uses the same
  200 ms and 80 px to tell a click from a drag.
- **Right click while filling** cancels only the box; the tower stays picked, and another right click
  drops it.
- **A box with nothing in it** selects nothing.
- **The question before Sell all pauses the run** and resumes it after the answer, like the pause menu.
- **No other button comes under a resting pointer:** when an action appears or disappears (all wrecks
  repaired, all tiles bought), the buttons only move up or down if the one under the pointer stays the
  same. Otherwise they wait until the pointer leaves, so a second click can't hit another action.
- **R with one tower selected** still repairs every wreck; only an area narrows it.
- **Ctrl+A counts for 3 seconds after Ctrl goes down.** The system can go on reporting a Ctrl whose
  release never arrived ([#254](https://github.com/vectorviolet/chokepoint/issues/254)); after that
  time A scrolls again whatever Ctrl reports. Cmd+A counts too (not tried on a Mac). It
  isn't listed in Settings > KEYS.

In the browser SDL already keeps Ctrl+A from selecting the page, so the engine needed no change.

## Still open

- [#140](https://github.com/vectorviolet/chokepoint/issues/140) (click a tile, then pick a tower) is
  close to a one-tile box. This entry doesn't settle it.
