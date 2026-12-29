# Select an area and act on everything in it (mockups)
<!-- index | refs: #294, #140, PR #298 | area: Controls, UI design -->

**Date:** 2026-12-29 · **Area:** Controls, UI design · **Issue:** [#294](https://github.com/vectorviolet/chokepoint/issues/294) · **PR:** [#298](https://github.com/vectorviolet/chokepoint/pull/298)

**Status: decided, not built yet.** The owner chose option B and settled the details below.

## Context

Play-testing 1.3.0, the owner found placing and managing many towers one by one boring, and
suggested holding the left mouse button to select an area, then upgrading, repairing or buying
everything in it at once. While the mockups were drawn, the owner added Ctrl+A to select the whole
map, Clear all and Sell all.

The pictures are drawn over real captures of a staged round 15. The counts and prices are computed from the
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

## Notes for the implementation

- A is also the camera's left key, and the keyboard camera ignores modifiers on purpose
  ([#254](https://github.com/vectorviolet/chokepoint/issues/254)): Ctrl+A must not scroll the map.
- In the browser, Ctrl+A must not select the page.
- A popup or a lost focus cancels the drag, as it cancels a button press today.
- Placing acts on the button's release today, so the drag needs a small distance before it counts.
- [#140](https://github.com/vectorviolet/chokepoint/issues/140) (click a tile, then pick a tower) is
  close to a one-tile box. This entry doesn't settle it.
