# Key tooltips on the HUD buttons
<!-- index | refs: #130, PR #267 | area: UI, controls -->

**Date:** 2026-12-27 · **Area:** UI, controls · **Issue:** [#130](https://github.com/vectorviolet/chokepoint/issues/130) · **PR:** [#267](https://github.com/vectorviolet/chokepoint/pull/267)

## Context

Every control panel button but two has a key, and only the tower bar showed its keys (the 1-4
badges). The others were listed in Settings > KEYS alone.

<img src="img/130-hud-tooltip.png" width="640">

## Decision

Chosen by the owner:

- Hovering a button with a key shows its name and the key (2026-11-04).
- The widget is pygamine's tooltip, 0.4 s delay, and the key is the game's own keycap, as on
  Settings > KEYS, in place of the Kenney Input Prompts icons considered first (2026-12-27).

<table>
<tr>
<td><img src="img/130-start-tooltip.png" width="320"><br>Start (Pause while the run goes).</td>
<td><img src="img/130-repair-all-tooltip.png" width="320"><br>Repair all.</td>
<td><img src="img/130-upgrade-planes-tooltip-tr.png" width="320"><br>In Turkish.</td>
</tr>
</table>

The tower buttons keep their tooltip, with the keycap added beside the name:

<img src="img/130-tower-tooltip.png" width="640">
<img src="img/130-tower-tooltip-tr.png" width="640">

Choices the issue didn't settle, made by Claude for review:

- The menu button has a key too (Esc), so it has a tooltip: "PAUSE MENU".
- The tooltip sits left of the control panel; below the button it would cover the next one.
- The maxed plane upgrade says "PLANES UPGRADED", with no keycap (its key does nothing then).
- The tower tooltip still shows at once, as it did; only the control panel's wait 0.4 s.
- A click hides a control panel tooltip until the pointer leaves the button (pygamine's rule).
- The tower tooltip now also hides behind the victory and game over popups.
- The hourglass and speed buttons have no key, so no tooltip. There is no HUD-hide button (Tab
  only), so nothing shows Tab.

## Rejected alternatives

- Kenney Input Prompts key icons: the owner chose the drawn keycaps.
- A tooltip declared in `panels.yaml` (`tooltip:`): the engine's loader makes its own `Tooltip`,
  which can't draw a keycap or be placed beside the button.
