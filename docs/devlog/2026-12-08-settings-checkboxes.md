# Checkboxes for the ON/OFF settings, and no PLAY and CREDITS titles
<!-- index | refs: #233, #234, #175, PR #235 -->

**Date:** 2026-12-08 · **Area:** UI, settings · **Issues:** [#233](https://github.com/vectorviolet/chokepoint/issues/233), [#234](https://github.com/vectorviolet/chokepoint/issues/234) (replaces [#175](https://github.com/vectorviolet/chokepoint/issues/175))

## Context

Every ON/OFF setting was a `< ON >` row: two arrows that both did the same thing and took two
keyboard stops. The Play and Credits pages repeated the word of the button the player had just
clicked as a title. Two small cleanups on the same pages and the same files, so one PR.

## Checkboxes

The owner's choice from the mockups was **option 1: the box where the `>` arrow is**, at the right
edge of the row (the other option put it in the middle, under the values). Before and after:

![DISPLAY before and after](img/233-settings-display-before-after.png)
![GAME before and after](img/233-settings-game-before-after.png)

- **Which rows:** the seven `TOGGLE_SETTINGS` (Show FPS, Reduce flashing, Version label, Skip intro,
  Pause on focus loss, Show tower ranges while placing, Hide tower panel while placing) and, in the
  browser, the Window mode row, which is the Fullscreen toggle there. Rows with more than two
  values (Window size, Window mode on the desktop, UI scale, Frame rate, Language) keep `< value >`.
  Saved keys, defaults and Reset are unchanged.
- **The art** is Kenney's UI Pack (CC0): the green box with a check mark for on. The empty box had
  to be darker than Kenney's gray one, which stood out more than a checked box on the dark panel.
  Three candidates on the real page, each idle, with the mouse on the empty and the checked box,
  and with the keyboard focus on each:

  ![Three empty boxes](img/233-empty-box-candidates.png)

  A is the gray box darkened, B a dark fill with a light outline, C a dark fill with a dim outline.
  **C** is the choice (made by the worker, within the issue's rule that an empty box must not stand
  out more than a checked one but still read as a box): A looks like a disabled button, B is the
  loudest of the three and still pulls the eye on a mostly-empty list.
- **Hover and focus:** the row's lighter background stays (the mouse's row, or the focused one), and
  the box itself swaps to a lighter picture when the mouse is on it or it has the keyboard focus,
  on both states, so an empty box never turns green and a checked one never turns gray:

  ![Idle, mouse on the box, mouse on the row, keyboard focus](img/233-checkbox-states.png)
- **Mouse:** a click anywhere on the row switches it, once (an invisible click area over the whole
  row takes the mouse; the box is only the keyboard's stop, so a click on the box can't count
  twice). The hand cursor shows over the whole row.
- **Keyboard:** one stop per row; Enter and Space switch it. "Enter never changes a row other than
  the lit one" still holds, and the focus survives a rebuild (UI scale, window resize).
- **Browser:** the Window mode row shows the checkbox there and stays `< value >` on the desktop.
  It is checked at once when clicked (the request) and shows the browser's real state once it has
  answered, so a refusal or Esc ends up unchecked, as the ON/OFF text did. The click goes through
  the same event path as before (a real user click):

  ![The Fullscreen box in the browser](img/233-web-fullscreen.png)
- `settings.on` and `settings.off` are gone from both language files: nothing else used them.

Rejected: option 2 (the box in the middle of the row, under the values), a lone ON/OFF word beside
the box, and a click on the box only (a whole-row click is what a list of switches usually does).

## Titles

The PLAY title is gone from the Play page and Continue sits where PLAY is on the main menu (New
Game and Back below it at the same spacing, so Back lands on SETTINGS's place). Since Continue now
appears under the mouse right after the click on PLAY, a test makes sure one click never also
triggers it (the release that opened the page is gone), and the same for Back. The CREDITS title is
gone from the scroller, which now goes from "a VECTORVIOLET game" to Developer, with the gap closed
up to match the gaps between the other sections. `credits.title` is removed from both languages.
Settings keeps its title, because the page has no logo.

![Play before and after](img/233-play-before-after.png)
![Credits before and after](img/233-credits-before-after.png)

**Why #175 (header plates) was dropped:** it planned a colored plate behind each page title. The
owner decided to remove the PLAY and CREDITS titles instead (they only repeated the button), and
Settings is the only title left, so there is nothing to put on a plate.

## Result

- Seven checkbox rows (and the browser's Fullscreen row) on DISPLAY and GAME; `SettingsRow` has an
  `area` (the click area) and a `platform` (the window mode row's two forms).
- Checked in both languages at 80, 100 and 125% UI scale, at 1920x1080 and 1280x720, and in the
  fake browser at 960x540 (default 125%): `tests/test_settings_layout.py`,
  `tests/test_settings_checkboxes.py`, `tests/test_web.py`.
