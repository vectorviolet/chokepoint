# Select an area and act on everything in it (mockups)
<!-- index | refs: #294, #140 | area: Controls, UI design -->

**Date:** 2026-12-29 · **Area:** Controls, UI design · **Issue:** [#294](https://github.com/vectorviolet/chokepoint/issues/294)

**Status: open.** The mockups below are for the owner to choose from; nothing is built yet.

## Context

Play-testing 1.3.0, the owner found placing and managing many towers one by one boring, and
suggested holding the left mouse button to select an area, then upgrading, repairing or buying
everything in it at once. Later the owner added Ctrl+A to select the whole map.

The pictures are drawn over real captures of round 15. The counts and prices are computed from the
towers in the scene with the game's own prices and its repair share (50%). The box holds 9 standing
towers (6 can be upgraded), 3 wrecks and 15 free tiles. Texts are in English only.

## The box

<img src="img/294-drag.png" width="640">

- The box snaps to whole tiles, so it is always clear what is in it. The outline is the game's
  yellow with a thin dark edge on both sides, because yellow alone vanishes on sand.
- Towers get a yellow outline, wrecks also a red wrench badge, free tiles a light square. The road
  and obstacles stay unmarked.
- A label over the box counts what is in it while dragging.
- A press and release without moving is still a plain click.

## Options: where the actions go

Both options show the same menu. Each action shows how many towers it affects and its total price
before the click. Pointing at one marks on the map what it would change.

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
| Mouse travel | Short: the drag usually ends next to it | Longer, but E, R and 1 to 3 act without moving |
| Covers | The road and towers beside the box | Little more than a selected tower's panel does today (348 x 402 px against 272 x 336) |
| Place | Has to flip sides near an edge or the HUD, and follow the camera and zoom | Always the same |
| Ctrl+A | Needs a second rule (at the pointer) | Nothing special |
| Consistency | A second place for tower actions | One tower or many: same place, same keys |

The menu at full size, in B's place: enough money, not enough money, and after Ctrl+A.

<img src="img/294-menu-full-size.png" width="760">

## Buying on every free tile

<table>
<tr>
<td><img src="img/294-buy.png" width="400"><br>The three towers are in the menu, each with its total. Pointing at one shows where they would stand.</td>
<td><img src="img/294-fill.png" width="400"><br>With a tower already picked, the drag fills the area on release, without the menu. The label shows the count and price.</td>
</tr>
</table>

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

- **Ctrl+A selects towers and wrecks only**, not free tiles, so its menu has no buying part.
- **The HUD's Repair all button and the R key both stay**, and always do the same thing: repair the
  wrecks in the selection, or every wreck when nothing is selected. In the pictures the price under
  the button follows the selection (270 $ with the box, 570 $ for the whole map).

Everything else is open. **Claude's recommendation is option B**: it leaves
the road and towers around the box in view, needs no placement rules, and works the same after Ctrl+A. Its longer mouse
trip is offset by the keys.

## Open questions for the owner

1. **Where do the actions show?** Recommended: B, the tower info panel's place.
2. **Not enough money for all?** Recommended: do as many as the money covers, cheapest first, as
   Repair all does now, with "3 of 6" shown before the click. Bought towers all cost the same, so
   they fill row by row from the corner where the drag began.
3. **Upgrade all: one level each, or to the top?** Recommended: one level each. The price stays
   predictable (2780 $ here, 4580 $ to the top) and pressing again goes one further.
4. **Sell all?** Recommended: not in the first version. It is the only action that can ruin a
   defense in one click. If wanted later, a red button with a question, Cancel focused.
5. **Dragging with a tower already picked: fill directly?** Recommended: yes. The label shows the
   price during the drag, and a right click before the release cancels it.
6. **Do E, R and 1 to 3 act on the selected area?** Recommended: yes, as the keys shown in the menu.
   1 to 3 then buy on every free tile instead of picking a tower, so one key press can spend a lot;
   leaving them as they are now is the careful choice.

## Rejected alternatives

- **Removing both the Repair all button and R**, since Ctrl+A could replace them: every repair would
  take Ctrl+A or a box and then a click, in the middle of a fight.
- **Removing only the button and keeping R:** the owner pointed out that it takes a function away
  from the mouse.
- **Ctrl+A including free tiles:** "buy on every free tile" would then cover the whole map.

## Notes for the implementation

- A is also the camera's left key, and the keyboard camera ignores modifiers on purpose
  ([#254](https://github.com/vectorviolet/chokepoint/issues/254)): Ctrl+A must not scroll the map.
- In the browser, Ctrl+A must not select the page.
- A popup or a lost focus cancels the drag, as it cancels a button press today.
- Placing acts on the button's release today, so the drag needs a small distance before it counts.
- [#140](https://github.com/vectorviolet/chokepoint/issues/140) (click a tile, then pick a tower) is
  close to a one-tile box. This entry doesn't settle it.
