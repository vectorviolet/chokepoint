# Settings layout: one panel, one line per setting, tabs on the left
<!-- index | refs: #149, PR #230 -->

**Date:** 2026-12-07 · **Area:** UI, settings · **Issue:** [#149](https://github.com/vectorviolet/chokepoint/issues/149) · **PR:** [#230](https://github.com/vectorviolet/chokepoint/pull/230)

## Context

The owner's note on 2026-11-11 was that the Settings tab buttons weren't centered, which made the
page feel unfinished. Looking at the page for the mockups, three more problems showed:

- A setting's name and its value were two centered lines with the `< >` buttons beside the value,
  so it was hard to tell which value belonged to which name.
- The text sat directly on the moving battle behind the menu.
- The tabs were green buttons like Back and Reset, so they looked like actions instead of a
  choice of page.

Room was also needed: Settings gets more rows (the CONTROLS tab, #129; more options in #119 and
#134), and the page already had six DISPLAY rows.

## Options

First the panel style. Both put each setting on one line (name left, control right, light gray
names, white values) and light up the row under the mouse:

<table>
<tr>
<td><img src="img/149-options-panel-a.png" width="400"><br>A: one dark panel with thin lines between the rows.</td>
<td><img src="img/149-options-panel-b.png" width="400"><br>B: one dark card per row.</td>
</tr>
</table>

Then where the tabs go, with style A:

<table>
<tr>
<td><img src="img/149-options-tabs-top.png" width="400"><br>1: tabs on top, in the panel.</td>
<td><img src="img/149-options-tabs-left.png" width="400"><br>2: tabs on the left, in a darker strip.</td>
<td><img src="img/149-options-scroll.png" width="400"><br>3: no tabs, one scrolling list with a heading per group.</td>
</tr>
</table>

(Numbers 1 to 3 are the mockups' own; the mockup of option 2 shows two rows lit by mistake, the
game lights one.)

## Decision

The owner picked one dark panel (A) and then the tabs on the left (2) on 2026-12-07, and the lead
had recommended both. The reasons given:

- A name and its value are on one line, so they can't be mixed up.
- Tabs as plain text in a strip don't look like buttons.
- There is room for #129, #119 and #134: a row is 80 px, and the strip holds four tabs (tested).
- The scrolling list (3) would be twice as tall as the visible area, and the engine's
  `ScrollingPanel` only scrolls by itself.

The numbers (1920x1080 layout, scaled with the UI scale like the other chrome):

- **Panel** at x 190, y 190, 1540 x 700, corner radius 14, black at alpha 195. The owner's
  mockups used 185 and was told the real one would be a little darker, because explosions show
  through; 185 to 205 was the range, and 195 reads best (Claude's pick, after looking at it in the game
  over an explosion; the battle still shows through).
- **Tab strip** the left 300 px, a darker translucent layer. Each tab is plain text (Anton 32,
  light gray) 76 px tall, 84 px apart. The open tab has yellow text, a lighter background and a
  yellow 8 px bar on its left edge. A hovered or keyboard-focused tab has white text and a faint
  lighter background, so it differs from an idle tab and from the open one.
- **Rows** 80 px apart: the name at the left (Fira Sans 30, light gray), the control in the right
  460 px (a column that is the same on every row and tab): a 56 px `<` button, the value in white
  Fira Sans Bold 34, a `>` button; or the slider and its percentage on AUDIO. Thin lines between
  rows (never for a row the browser hides). The row under the mouse, or the one holding the
  keyboard focus, gets a lighter rounded background. Only one row is lit: the one the mouse or
  the keyboard moved to last (so opening Settings with the keyboard lights the focus, never a
  row the mouse happens to rest on). A held press on a slider keeps that slider's row lit while
  the pointer wanders. When the mouse moves from one row's arrow to another row's name, the
  keyboard focus leaves the old arrow for the open tab's button, so only one row looks selected
  and Enter can't change a row that isn't lit (the lead's rule, from the PR review).
- "SETTINGS" is the only title (centered, y 60) and the logo is not shown on this page. The
  music button is unchanged. No scrolling.
- Back and Reset are smaller and line up with the panel (see "Back and Reset" below).

How it is built: the rows and tabs are in `config/panels.yaml` with object templates (a row is an
invisible 80 px object with the line's objects as its children, so a new row is a small copy). The
loader can't draw a rounded translucent panel, per-state backgrounds or the row highlight, so one
small class, `SettingsBackdrop` (`src/ui/settings_backdrop.py`), draws those from cached surfaces
(with `ALPHA_BLIT`) and `SettingsTabs` tells it what to light every frame. The tab buttons are
real hoverable buttons without a picture (`SettingsTabButton`), so the mouse, the focus and the
hand cursor work as for any button. The tab text color is set from code, since per-state text
color is not in the engine yet (pygamine #55).

The web build's hidden rows (Window size and Frame rate on DISPLAY, Skip intro on GAME) now use
one list, `WEB_HIDDEN_ROWS`. Skip intro used to leave an empty slot at the top of the GAME tab in
the browser (only DISPLAY closed its gaps); `close_hidden_rows` now closes them on every tab.

### Back and Reset

The first build kept Back and Reset as they were (375 x 100, Anton 48 and 36, at x 93 and 493).
Next to the new panel they were much bigger than everything else on the page, stuck out to the
left of the panel, and Reset sat right beside Back although it restores everything without
asking. The owner picked option 1 from three mockups (2026-12-07):

- Back: 300 x 72 at (190, 914): its left edge is the panel's and it is as wide as the tab strip.
- Reset: 340 x 72 at (1390, 914): its right edge is the panel's right edge (1730).
- Both texts Anton 34, the same size. The panel ends at y 890, so the gap is 24 px.
- Colors, hover look, actions and keyboard order are unchanged. Only the Settings page changed;
  Back on the Play and Credits pages is as it was (#134 looks at those).

<table>
<tr>
<td><img src="img/149-backreset-current.png" width="400"><br>The look before.</td>
<td><img src="img/149-backreset-chosen.png" width="400"><br>Chosen (option 1).</td>
<td><img src="img/149-backreset-rejected.png" width="400"><br>Rejected (option 2).</td>
</tr>
</table>

The chosen option in Turkish, the longest texts ("VARSAYILANA DÖN" fits in 340 px):

<img src="img/149-backreset-chosen-tr.png" width="400">

## Rejected alternatives

- Tabs on top (option 1), one card per row (B): the owner picked the other style and layout;
  no separate reasons were given.
- One scrolling list (option 3): see above.
- Back and Reset inside the panel (rows at its bottom): it costs one row of space and Back
  would look like a tab.
- The other Back/Reset mockup (option 2, above): not chosen by the owner.

## Result

The lit row (the mouse on Frame rate):

<img src="img/149-after-highlight.png" width="640">

DISPLAY, AUDIO and GAME before and after, in English:

<table>
<tr>
<td><img src="img/149-before-display.png" width="400"><br>Before: DISPLAY.</td>
<td><img src="img/149-after-display.png" width="400"><br>After: DISPLAY.</td>
</tr>
<tr>
<td><img src="img/149-before-audio.png" width="400"><br>Before: AUDIO.</td>
<td><img src="img/149-after-audio.png" width="400"><br>After: AUDIO.</td>
</tr>
<tr>
<td><img src="img/149-before-game.png" width="400"><br>Before: GAME.</td>
<td><img src="img/149-after-game.png" width="400"><br>After: GAME.</td>
</tr>
</table>

Turkish (the longest names), the browser's DISPLAY and Settings opened from the pause menu:

<table>
<tr>
<td><img src="img/149-before-tr-game.png" width="400"><br>Before: GAME in Turkish.</td>
<td><img src="img/149-after-tr-game.png" width="400"><br>After: GAME in Turkish.</td>
</tr>
<tr>
<td><img src="img/149-before-web-display.png" width="400"><br>Before: DISPLAY in the browser.</td>
<td><img src="img/149-after-web-display.png" width="400"><br>After: DISPLAY in the browser.</td>
</tr>
<tr>
<td><img src="img/149-before-pause-display.png" width="400"><br>Before: Settings opened from the pause menu.</td>
<td><img src="img/149-after-pause-display.png" width="400"><br>After: Settings opened from the pause menu.</td>
</tr>
</table>

The slider keeps the engine's look (a 28 px bar with a round handle of the same height); the
mockup drew a thinner bar with a bigger handle, which the engine's slider can't do without a
change in pygamine. Tests: `tests/test_settings_layout.py` (both languages, 1920x1080 and
1280x720, desktop and the fake browser) and `tests/test_settings_tabs.py`.

## Revisit if

- The CONTROLS tab (#129) needs more rows than fit in 700 px (eight rows fit): then scroll, or
  split it into groups.
- The UI scale setting (#134) changes the sizes of Back and Reset (the Play and Credits pages
  still use the big ones), or the panel's.
