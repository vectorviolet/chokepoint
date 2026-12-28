# Every menu by keyboard alone
<!-- index | refs: #271, PR #278 | area: UI, controls -->

**Date:** 2026-12-28 · **Area:** UI, controls · **Issue:** [#271](https://github.com/vectorviolet/chokepoint/issues/271) · **PR:** [#278](https://github.com/vectorviolet/chokepoint/pull/278)

## Context

The menus could only partly be used without a mouse. A Settings row with a value took two stops (its
`<` and its `>`), sliders took none, the popups and Credits had no keyboard focus, and Esc left
Settings from anywhere.

## Options

- **A row with a value:** keep the two arrow buttons as stops, or make the row one stop that Left and
  Right change.
- **Esc in Settings:** leave at once, as it did, or step back to the tab first.
- **Where the keys are known:** in each menu, or in one place that turns keys into actions.

## Decision

By the owner (2026-12-28):

- Menus react to actions (up, down, left, right, confirm, back). One place maps keys to them, so a
  controller can later send the same actions. No controller code yet.
- Each setting is one stop, sliders included. Left and Right change a list or a slider; a held key
  repeats on a slider. Enter or Space flips a checkbox.
- Right (or Enter on the open tab) goes into the tab. Down from the last tab goes to Back.
- **Esc goes from a row back to its tab button, and a second Esc leaves Settings.** When the mouse
  was used last, Esc leaves at once. A controller's B button will do the same.
- The popups take the same keys, the first button focused. A key that was down when a popup opened
  presses nothing.

Choices the issue didn't settle, made by Claude for review:

- The music button is a focus stop on the main menu, Play and Credits (Left, or Up, to reach it)
  rather than getting a key of its own.
- A selected slider row is the lit row, as the mouse lights it. A selected list row also shows both
  arrows in their focused look.
- A held slider key steps at once, then every 60 ms after 400 ms, and the volume or speed is saved
  when the key is released, as a mouse drag is.
- A volume, which has no step of its own, moves by 5%.
- The window's close button still leaves Settings at once; only the Esc key steps back first.
- A key press acts on the page where it began, or not at all: if the tab, page or popup changes
  while the key is down (or the window loses focus, or the panels are rebuilt), its release does
  nothing. Overlapping presses on one page all count, in the order released, so fast typing loses
  nothing. Left/Right on a list or slider acts as it goes down and its release is spent.
- Whether the mouse or the keyboard was used last is kept over a panel rebuild (Reset, UI scale,
  window resize), and F11 doesn't count as keyboard input.
- One control is lit: a key that moves the focus, or a page or popup shown again, drops the hover
  left under a resting mouse until the mouse moves.

## Rejected alternatives

- Keeping `<` and `>` as keyboard stops: two presses of Down per row, and no way to reach a slider.
- The engine's key repeat (`pygame.key.set_repeat`): it would repeat every key in the game, the
  battle's Space included.

## Result

A slider row, a list row and the pause menu with the keyboard focus:

<img src="img/271-slider-row.png" width="640">
<img src="img/271-list-row.png" width="640">
<img src="img/271-pause-focus.png" width="640">
