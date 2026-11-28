# UPG PLANES button as an icon, with key U
<!-- index | refs: #131, #141, #144, PR #137, PR #147, PR #205 -->

**Date:** 2026-11-04 · **Area:** UI, controls · **Issue:** [#131](https://github.com/vectorviolet/chokepoint/issues/131)

## Context

The plane upgrade was a text button, "UPG PLANES" ("UÇAK GELİŞTİR" in Turkish), wider than its 60 px
button, with the price and "MAX" on hover. Every other control button in the column is an icon, so
the text stuck out, and the label needed its own width checks in both languages. The owner decided
on 2026-11-04 to replace the text with an icon, a small plane with an upgrade arrow, and to add the
shortcut U.

## Options

Before, in English and Turkish, and after (the same icon in both languages):

<table>
<tr>
<td><img src="img/131-hud-before-en.png" width="170"><br>Before (English).</td>
<td><img src="img/131-hud-before-tr.png" width="170"><br>Before (Turkish).</td>
<td><img src="img/131-hud-after.png" width="170"><br>After: the icon, no text.</td>
</tr>
</table>

## Decision

The owner decided on the icon and on U (issue #131). Claude chose how it is built:

- **The icon** is composed from two Kenney CC0 sprites already in the repo's packs: the plane
  tower's own sprite (Tower Defense Top-Down, `towerDefense_tile271`), rotated nose-up, and the UI
  Pack's `icon_arrow_up_dark`, tinted yellow. Both get a dark outline so they read on the green
  button at the size they're drawn (48 px in a 60 px button). A gray plane with a green arrow was
  tried first and the arrow vanished against the green button. The file is
  `assets/images/hud/icons/icon_upgrade_planes.png`, listed in `SOURCES.yaml`.
- **Once bought**, the button and its icon are both grayed (the icon gets a grayed copy of itself,
  like the buy buttons' disabled looks) and clicks do nothing, as before.
- **U** runs the same method as a click (`_upgrade_planes`): affordability, max level, the click
  or denied sound and the money flash are one code path. Like Space and Shift it ignores key repeat
  and Ctrl/Alt/Meta chords, works with the HUD hidden, and waits while the pause menu or a popup
  has the input.
- The strings `hud.upgrade_planes` and `hud.maxed` and the text object are removed: nothing else
  used them.

## Update: centered plane (#141)

In the #137 review the owner noticed the icon looked off-center on its button: the plane sat in the
lower left and the arrow in the upper right. On 2026-11-04 the owner decided to put the plane in
the middle of the image and let the arrow overlap it
([#141](https://github.com/vectorviolet/chokepoint/issues/141)). Claude recomposed it from the same
two Kenney sprites at the same display size (48 px in the 60 px button): the plane (92 px wide,
dark outline) sits 8 px left of and 8 px below the 128 px canvas center, and a smaller yellow arrow
(58 px wide) sits in the top right corner, above the plane's upper right and just touching its right
wing, clear of the nose, drawn on top. Moving the arrow only a few pixels was not enough: it read as
part of the wing, so it went to the corner and the plane moved down and left to keep the nose clear.

<table>
<tr>
<td><img src="img/141-before.png" width="160"><br>Before: plane low left, arrow high right.</td>
<td><img src="img/141-after.png" width="160"><br>After: plane centered, arrow over its wing.</td>
</tr>
</table>

The arrow had to shrink (58 px instead of 64 px: at 64 px it hid the plane's nose), so it
reads slightly smaller than before. The icon was still shown at 48 px then; the next update changes that.

## Update: grayed when unaffordable, yellow once bought (#144)

On 2026-11-04 the owner decided to gray the button out whenever the upgrade can't be afforded, the
way the tower buy buttons are, and to try the icon at 32 px like the hourglass and keep-placing
icons in the same column
([#144](https://github.com/vectorviolet/chokepoint/issues/144)). After seeing it, the owner changed
two things (the 32 px try and the gray "maxed" look).

- **Gray when unaffordable.** `GameHUD.refresh_plane_upgrade()` runs from the same
  `_check_purchasing_power` as `refresh_buy_buttons()`, so it follows the money live in both
  directions. Button and icon use the buy buttons' `disabled` state, built by the same
  grayscale-and-darken helper. Hover matches the buy buttons: an unaffordable button still shows its
  normal hover look. Clicking or pressing U while unaffordable is unchanged (the denied sound and
  the money flash).
- **Yellow once bought.** The gray "maxed" look was hard to understand: gray reads as "can't
  afford", not as "you own this". The maxed button now uses the yellow `btn_active` look that the
  column already uses for "on" (x2, auto-pause, keep placing), and the icon stays in full color.
  It stays yellow while hovered, and clicks are still ignored. Maxed wins over unaffordable, so it is
  yellow at any amount of money. Both looks are states in `config/panels.yaml`.
- **Icon size.** 32 px was tried and found too small (the plane and arrow lose their detail, and
  grayed it was faint), so the icon stays 48 px.

Before and after, each in the order affordable, unaffordable, maxed (the column is shown at 2x):

<table>
<tr>
<td><img src="img/144-before.png" width="540"><br>Before: never grayed until bought, then gray.</td>
<td><img src="img/144-after.png" width="540"><br>After: gray when unaffordable, yellow with the full-color icon once bought.</td>
</tr>
</table>

Rejected for the maxed look: keeping it gray (hard to understand), yellow without the arrow on the
icon, and a green button with a check badge.

## Rejected alternatives

- Keeping the price on hover: it would draw over the icon. The price belongs in the button's
  tooltip, which is its own card ([#130](https://github.com/vectorviolet/chokepoint/issues/130)).
- Putting U into an input map: that is the key-bindings card
  ([#129](https://github.com/vectorviolet/chokepoint/issues/129)); U is checked directly like Space
  and Shift for now.

## Result

The button is language-neutral and U upgrades the planes. Covered by `tests/test_keep_placing.py`
(U buys it, is denied when unaffordable, does nothing once maxed or on repeat/chords, waits for
the pause menu and popups; the affordability gray, live in both directions, the yellow full-color maxed look, maxed winning) and `tests/test_game_hud.py`.

## Revisit if

- The icon is still hard to read next to the others on a small window.
- Players miss the price before the tooltip card (#130) lands.
