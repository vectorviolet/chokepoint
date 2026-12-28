# Upgrade and sell buttons move into the tower info panel
<!-- index | refs: #32, PR #273 | area: UI -->

**Date:** 2026-12-28 · **Area:** UI · **Issue:** [#32](https://github.com/vectorviolet/chokepoint/issues/32) · **PR:** [#273](https://github.com/vectorviolet/chokepoint/pull/273)

## Context

A selected tower's upgrade (repair) and sell buttons hung above it on the map, with their prices.
They covered the tiles and towers behind them and took their clicks, while the tower's stats and
upgrade preview were already in the info panel on the left.

## Options

Mockups drawn over the game:

<table>
<tr>
<td><img src="img/32-option-a-panel.png" width="400"><br>A: at the bottom of the info panel.</td>
<td><img src="img/32-option-b-bar.png" width="400"><br>B: a bar of their own above the tower buttons.</td>
</tr>
</table>

<img src="img/32-option-a-states.png" width="640">

A's buttons: can upgrade, not enough money, max level, wreck.

## Decision

The owner chose **A** on 2026-12-28: the stats, the upgrade preview and the buttons are in one
place, and nothing new covers the map.

- Left: upgrade (green, icon and price), gray with a red price when the money is short, yellow MAX
  at the top level, the wrench and the repair price on a wreck. Right: sell (red, icon and refund).
- A plane has no buttons, and its panel is shorter by them.
- The buttons hide with the panel (Tab, placing a tower). Keys for them come later
  ([#272](https://github.com/vectorviolet/chokepoint/issues/272)).

Choices made by Claude while building it, for review:

- They are ordinary panel objects in `config/panels.yaml`, so the panel can move elsewhere later
  without code changes.
- A click on an unaffordable upgrade or repair plays the denied sound and flashes the money, like
  other refused purchases.
- An upgrade or repair now plays the button click, like the other HUD buttons; a sale still has its
  coin clink only.
- MAX is the same picture as before, on the yellow button (the mockup drew plain text).
- A click needs the press and the release on the same button, with the same tower's panel up and
  nothing in between (a popup, the panel hidden, a lost focus).

## Hover look

The first build used the other buttons' hover, a light gray picture: the white price and icon nearly
disappeared just as the player was about to click, and a hovered upgrade looked like an
unaffordable one. Two options:

<img src="img/32-hover-options.png" width="640">

1. The button keeps its color and gets lighter; the text stays white.
2. Today's light gray with a dark price and icon.

The owner chose **1** on 2026-12-28: the text stays readable, each button keeps its color (and so
its meaning), and the gray stays for "can't afford" alone. Option 2, rejected, would have made a
hovered button and an unaffordable one differ only in the text's color.

As built (Claude's choices, for review):

- A code tint: each button's own picture, 16 lighter on each color channel, on these two buttons
  only. No new asset. The picture above lifted by 38, which cost more contrast.
- White on the fill, contrast ratio: upgrade 2.50 idle and 2.11 hovered, sell 4.19 idle and 3.56
  hovered.
- An unaffordable upgrade or repair has no hover look (the hand cursor and the refusal stay).
- The HUD's grayed plane upgrade and Repair all buttons got the same rule later
  ([#276](https://github.com/vectorviolet/chokepoint/issues/276)).

<img src="img/32-hover-final.png" width="640">

## Result

<table>
<tr>
<td><img src="img/32-before.png" width="400"><br>Before.</td>
<td><img src="img/32-after.png" width="400"><br>After.</td>
</tr>
</table>

<img src="img/32-after-states.png" width="640">

In the game: can upgrade, not enough money, max level, wreck, plane.

## Rejected alternatives

- **B, a bar above the tower buttons:** it still covers part of the map, away from the stats it
  belongs to.
