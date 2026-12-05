# Placement hides the HUD, and spending shows feedback
<!-- index | refs: #138, #139, PR #222 -->

**Date:** 2026-12-05 · **Area:** UI, feedback, settings · **Issues:** [#138](https://github.com/vectorviolet/chokepoint/issues/138), [#139](https://github.com/vectorviolet/chokepoint/issues/139) · **PR:** [#222](https://github.com/vectorviolet/chokepoint/pull/222)

## Context

Two ideas from the owner's review of #136 (2026-11-04). While you place a tower the HUD covers
the map you are placing on (#138), and spending coins has no feedback of its own, unlike earning
them (#139). The owner's decisions for #138 are in the issue: hide the info panel, lives, round
and the button panel while placing, keep the coin amount, and add a setting for the tower panel.
For #139 the issue fixes the idea (a red "-amount" by the counter and a short red tint) and
leaves the exact look to the owner's eyes.

## Options

Placing a tower, before and after (tower 2 picked, tower 3 selected):

<table>
<tr>
<td><img src="img/138-placing-before.png" width="400"><br>Before: everything stays, the selected tower's info panel and buttons included.</td>
<td><img src="img/138-placing-setting-off.png" width="400"><br>After, "Hide tower panel while placing" OFF (default): only the coin counter and the tower panel stay.</td>
<td><img src="img/138-placing-setting-on.png" width="400"><br>After, setting ON: the tower panel hides too (keys 1-4 still switch the type).</td>
</tr>
</table>

With "Keep selection while buying" ON the selected tower and its range ring stay, but its info
panel and its sell/upgrade buttons hide (a click places a tower, so the buttons would be dead):

<img src="img/138-placing-keep-selection.png" width="400">

The new row on the GAME tab (the rows are 92 px apart now, the title, tabs and tab content sit
40 px higher and Back/Reset 30 px lower, to fit a fifth row):

<img src="img/138-game-tab.png" width="400">

The spend effect while upgrading the selected tower: before, then 50, 150, 300 and 500 ms after the click:

<img src="img/139-spend-effect.png" width="640">

In the game (250 $ spent a moment ago):

<img src="img/139-spend-full.png" width="400">

## Decision

The owner decided the behavior (#138) and the idea (#139). Claude chose the details the issues
leave open, to be checked by the owner:

- Hiding reuses the HUD slide of the Tab key: the groups slide off their nearest edge in 200 ms and
  take no clicks or hover the moment they start to hide. Tab and placement hide independently (after
  placement a Tab-hidden HUD stays hidden). `HudSlide.set_placement_hidden()` is told by the game
  every frame, so a purchase, a right-click cancel, a load or a new game all restore the HUD the
  same way.
- Lives don't peek back during a placement (the bell and the red edge still tell you); the coin
  counter is never hidden. Hotkeys (Space, U, Shift, 1-4) keep working, as they do under Tab.
- The spend effect has one source: `GameState.decrease_money()` reports every spend to its
  spend listeners, and `Game._on_money_spent()` starts the floating "-$N" (`ui/spend_feedback.py`)
  and the counter's tint. Tower buy, tower upgrade and the plane upgrade all go through it; a
  refused purchase spends nothing and keeps its own denied flash. It follows the kill reward's text:
  the same bold font, size, outline and fade, in red, on real time (plays out while paused, ignores
  x2/x4), and it is only drawn, so it never takes a click. It sits to the right of the counter
  (below it it would cover the tower info panel when you upgrade a selected tower) and rises 24 px
  in 0.8 s. The counter turns red for 0.35 s.
- Reduce flashing skips the counter's tint and keeps the text (the kill reward's text stays too).

## Rejected alternatives

- A separate hide mechanism for placement: the Tab slide already hides, unclicks and restores
  objects; a second system would have to duplicate that.
- Hiding the money counter too: the owner wants it always visible, and it carries the spend effect.
- Putting the spend effect into the three spend sites: three places to keep in step; one
  listener on `decrease_money()` can't be forgotten by a fourth way to spend.

## Result

Hiding is tested on a real `Game()` (hidden objects take no clicks, everything returns after a
purchase and a cancel, setting on and off, Keep selection, Tab) and the spend effect fires once per
spend for a tower, an upgrade and the plane upgrade, in `tests/test_placement_hud.py`.

Merged in PR #222.
