# Keys for the selected tower: upgrade, repair, sell
<!-- index | refs: #272, PR #279 | area: Controls, UI -->

**Date:** 2026-12-28 · **Area:** Controls, UI · **Issue:** [#272](https://github.com/vectorviolet/chokepoint/issues/272) · **PR:** [#279](https://github.com/vectorviolet/chokepoint/pull/279)

## Context

The upgrade (repair) and sell buttons moved from above the tower into its info panel
([entry](2026-12-28-tower-buttons-in-the-panel.md)). The panel is at the left edge of the screen,
farther from the selected tower than the old buttons were, so using them means a longer mouse trip.

## Options

Buttons only, or buttons plus keys for the selected tower.

## Decision

The owner decided on 2026-12-28: **E** upgrades the selected tower (a wreck: repairs it) and **X**
sells it.

- A key does exactly what its button does: the same rules, sounds, denied sound and money flash.
  At the max level E does nothing, like MAX.
- A plain press, once per press, like U and R; it also works while the HUD is hidden.
- Both can be rebound in Settings > KEYS, in two rows under the tower keys.
- A settings file from before keeps its bindings; if E or X is taken there, the new action gets a
  spare letter.
- The panel's two buttons show a tooltip with their name and key.

<table>
<tr>
<td><img src="img/272-keys-en.png" width="400"><br>KEYS, English.</td>
<td><img src="img/272-keys-tr.png" width="400"><br>KEYS, Turkish.</td>
</tr>
</table>

Choices made by Claude while building it, for review:

- The new rows are level with PAUSE MENU and FULLSCREEN. Down from the tower keys goes to them and
  then to Back; Right goes to UPGRADE PLANES, the nearest row on the right that can be rebound;
  Left from the right column is unchanged (the tower keys are nearer than the new rows).
- The tooltip sits right of the info panel, level with its button, so it covers neither the
  buttons nor the numbers.

## Result

<img src="img/272-tooltip.png" width="640">

## Revisit if

- Players sell a tower by accident with X (there is no confirmation, as with the button).
