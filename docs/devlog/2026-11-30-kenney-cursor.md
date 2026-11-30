# Kenney mouse cursor: pointer, hand and crosshair
<!-- index | refs: #172, PR #219 | area: UI -->

**Date:** 2026-11-30 · **Area:** UI · **Issue:** [#172](https://github.com/vectorviolet/chokepoint/issues/172) · **PR:** [#219](https://github.com/vectorviolet/chokepoint/pull/219)

## Context

The game used the system arrow everywhere. Highrise already uses a Kenney cursor, but draws it as a
sprite every frame, so it lags one frame behind the real mouse. pygamine added named hardware
cursor states for this (`Mouse.set_cursors()`, its ADR 0011, pygamine #87): the OS draws the cursor,
so it never lags, and pygamine scales it with the window. The same PR bumps pygamine to d9e89fd.

## Decision (lead; the owner delegated it)

Three states, all from Kenney's [Cursor Pack](https://kenney.nl/assets/cursor-pack) (CC0), the
`Outline/Default` 32x32 set:

| State | Sprite | Shown | Hotspot (px in the sprite) |
|---|---|---|---|
| `pointer` | `pointer_c` | menus, HUD, bare map | (4, 2), the arrow's tip |
| `hand` | `hand_point` | buttons and sliders, tower buy buttons, towers and planes you can select, the selected tower's upgrade and sell buttons | (9, 2), the fingertip |
| `crosshair` | `target_a` | on the map while a tower is being placed | (15, 15), the center of the cross |

![The three cursors on grass (top) and sand (bottom), zoomed 3x](img/172-cursors-grass-sand.png)

![Placing a tower with the crosshair](img/172-placing-crosshair.png)

## Options

![Rows 1-2: the Outline set on grass and sand; rows 3-4: the Basic set. Columns: pointer_c, pointer_a, hand_point, target_a, cross_small, target_round_a](img/172-cursor-options.png)

Left to right: `pointer_c` (chosen), `pointer_a`, `hand_point` (chosen), `target_a` (chosen),
`cross_small`, `target_round_a`. The top two rows are the Outline set, the bottom two the Basic set.

- **Style:** the Outline set (chosen) / the Basic set (white fill, no outline). The Basic cursors
  vanish on the sand; the black outline reads on both the green grass and the sand, and matches the
  HUD's dark panels and white text.
- **Arrow:** `pointer_c` (chosen, the one Highrise uses) / the smaller `pointer_a`. The bigger arrow
  is easier to find on a 1920x1080 screen.
- **Placement cursor:** `target_a` (chosen, a gapped cross, so the tile you aim at stays visible) /
  `cross_small` / the round `target_round_a`.
- **Scaling:** whole numbers only (`integer_scale=True`), so the pixel art keeps uniform pixels at any
  window size; it steps from 1x to 2x instead of blurring.

## Where the state is chosen

One place: `Game._update_cursor()`, once per frame at the end of `update()`, through
`GameCursor.update()` (`src/ui/game_cursor.py`). Nothing else switches the state, so two callers
can't fight over it. The hand is for a hoverable widget (a button with a hover look, a slider) or a
buy button (`TowerPlacementController.cursor_target()`); on the map the controller reports
`place` while placing and `select` over a plane or a ground tower, in the order a click picks (plane, then enemy, then tower: an enemy standing on a tower gets the click, so no hand there). While a popup (pause menu, victory, game
over) is open only the popup's own widgets count and the map reports nothing, as the clicks do. Icons laid over a button and the maxed plane-upgrade button (clicks ignored) get no hand of their own. The
HUD slid away with Tab has no hover, as no click (`visible` is False). The cursor is a hardware
cursor: it never gets into `scripts/capture_readme.py`'s captures, which draw the game surface only.

## Rejected

- **The per-frame sprite cursor** (Highrise's `set_cursor_image`): it lags one frame behind the
  mouse, freezes when the game stalls, and has to be hidden from every capture.
- **A hand over every empty buildable tile:** a click on one does nothing unless a tower is being
  placed, and then the crosshair shows. Not added.
- **A hand over enemies:** they move and a click only shows their HP; the hand stays for what you
  build and sell.
- **Forcing the hardware cursor on the web:** pygamine's default stays, as its ADR leaves the
  browser check to the owner. So on the web the cursor is the same Kenney sprite drawn by the game
  each frame (`Mouse.draw()`, at design size, the system arrow hidden): it can lag a frame there,
  and it replaces the system arrow the browser build showed before.

## Result

On desktop the cursor follows the mouse exactly (the browser draws it itself, see above), changes by where a click would go, and its hotspots are tested
against the sprites (`tests/test_game_cursor.py`).
