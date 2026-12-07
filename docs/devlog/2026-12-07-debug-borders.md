# World borders and object counts in debug mode
<!-- index | refs: #224, PR #231 | area: Tooling, debug -->

**Date:** 2026-12-07 · **Area:** Tooling, debug · **Issue:** [#224](https://github.com/vectorviolet/chokepoint/issues/224) · **PR:** [#231](https://github.com/vectorviolet/chokepoint/pull/231)

## Context

pygamine v1.1.0 added two debug keys to every game (its ADR 0014): F1 for an info panel and F2 for
outlines of the current screen's UI objects. The world's sprites are drawn through the camera, so
the engine can't find them; it gives the game a hook for them (`Application.draw_debug_borders()`)
and one for extra panel lines (`debug_lines()`). #224 is Chokepoint's part: borders for the towers,
enemies, shots and planes that stay right at every zoom, the area the game really uses for each,
and the counts of enemies, towers and shots in the F1 panel. The old "StateObject Info" block in
`draw_debug()` showed the main menu's Play button during a battle, and the card suspected a
`SysFont` created every frame.

## What it shows

F2 in a battle (the HUD's own outlines come from the engine):

<table>
<tr>
<td><img src="img/224-f2-zoom1.png" width="400"><br>Zoom 1.</td>
<td><img src="img/224-f2-zoom2.png" width="400"><br>Zoom 2: every box and radius is scaled with the camera.</td>
</tr>
</table>

| Color | What it is |
|---|---|
| green | The sprite as drawn: a box per drawn surface (a turret and its platform, a tank's hull and its turret, a plane and its shadow, a missile with its flame, a shot). |
| red | The area a shot uses. A missile (`Projectile`) and a tank's shell (`TankBullet`) explode within their `EXPLODE_DISTANCE` of the target's position: a circle of that radius around the shot. A `Bomb` damages enemies whose position is within `radius` of it: that circle around the bomb. Muzzle flashes hit at once and have no area: only the green box. |
| white | A small cross on the `position` of every tower and enemy, the point those distances are measured to. |
| cyan | The click area: an enemy or a plane is picked inside its sprite rect grown by `ENEMY_CLICK_PADDING`, a ground tower by its tile. A tile is exactly as big as the tower's platform box, so there the shared outline alternates cyan and green dashes (both stay visible, on the real edge). |
| magenta | A tower's range (a plane's `range` is its bombs' splash radius) and the heavy cannon's blind spot as the inner circle. Only for the tower under the mouse and the selected one. |
| yellow | The object under the mouse, the one a click would pick (plane, else enemy, else ground tower), with a label: kind, level and HP. |

<img src="img/224-f2-tower-edge.png" width="640">

A ground tower up close (zoom 1, enlarged 10 times): the tile and the platform box coincide, so their edge alternates cyan and green; the larger green box is the rotated turret.

<img src="img/224-f2-hovered-cannon.png" width="640">

The hovered heavy cannon, with its range and its blind spot.

F1 adds three lines at the end of the engine's panel, during a battle only (none on the menus):
the enemies, the towers (ground and planes apart) and the shots in flight, orphans included (a shot
whose shooter was sold or died) and muzzle flashes left out.

<img src="img/224-f1-counts.png" width="640">

The old Play button entry is gone from the block at the top left; the mouse and camera entries stay.

## Decision

- **Range circles only for the hovered and the selected tower** (lead's decision). The issue says
  "the tower's range", but with many towers the circles overlap into noise, and the owner already
  rejected that look for the placement ranges (#227). Hovering a tower is enough to read its range.
- **The numbers come from the game's code.** Radii are the shots' own constants and `radius`; the
  click areas are two small functions extracted from the placement controller (`click_rect()`,
  `tile_rect()`) that the clicks use too, so a change there moves the borders with it. What a click
  picks is `TowerPlacementController.object_at()`, the same order as `_handle_selection()`. A plane's
  shadow and a tank's turret got small accessors for the same reason (the way each is placed was
  inside `draw()`). Sprite boxes are worked out the way `Camera.draw()` blits; a test draws each kind
  alone and compares the box with the drawn pixels at zoom 1, 0.5 and 2, and after the camera moved.
- **Hover follows the click order, buttons included.** Over the selected tower's sell or upgrade button nothing is highlighted, because a click there sells or upgrades.
- **Shared edges alternate colors.** The first version drew the tile first and the platform box over it, hiding the cyan. Drawing the tile on top would hide the green instead, and moving it off the real edge would misstate the click area, so where the two coincide the edge is dashed in both colors.
- **The borders are drawn with the battle, not in the engine's hook.** The hook runs after the HUD
  and the popups, so the outlines would cover both. Drawn at the end of the battle layer (inside the
  game area's clip) they sit under the HUD like the sprites do, and nothing is drawn under a popup.
  The menu demo's battle has no borders. `draw_debug_borders()` stays the engine's empty hook.
- **Cost.** With F1 and F2 off the only addition to a frame is one flag check; `test_frame_work.py`
  is unchanged. With F2 on the borders create no surface and render no text (labels are cached by
  the engine); a test measures this on the heavy benchmark scene.
- **The `SysFont` per frame** is already solved: `Debug.get_font("Consolas", 20, system=True)`
  caches the font, and a test checks it is created once.

## Rejected alternatives

- **Range circles for every tower at once.** Readable with two towers, noise with the six of this
  test scene (and a real run has dozens):

  <img src="img/224-f2-all-ranges-rejected.png" width="640">

- **Drawing in `draw_debug_borders()`.** Simplest, but the outlines then cover the HUD and the
  pause menu; preventing that would have meant clipping out every HUD rect.
- **Copying the click padding and the tile size into the debug module.** It would drift the first
  time the clicks change.

## Result

Merged in PR #231. One thing the borders show: a tower-2 missile's surface is padded by the
width of its trail flame on both sides (the flame fills one side), so its green box is wider than
the visible pixels. The box is what the game blits and rotates, so that is what is shown.
An enemy has no level in the code (only its type), so its label has the type and HP.

## Revisit if

- A hit box is added to the game: it should get its own color here.
