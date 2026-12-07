# Frame rate and Show FPS settings
<!-- index | refs: #118, PR #229 | area: UI, settings -->

**Date:** 2026-12-07 · **Area:** UI, settings · **Issues:** [#118](https://github.com/vectorviolet/chokepoint/issues/118) · **PR:** [#229](https://github.com/vectorviolet/chokepoint/pull/229)

## Context

#118 asked for an FPS limit and a Show FPS counter on Settings > DISPLAY (owner decision
2026-11-03). The owner refined it twice. On 2026-11-12 the limit became one list, "Frame rate",
whose default is the screen's own refresh rate (a change from today's fixed 165 cap). On
2026-12-06 VSync was dropped for now: with pygame-ce, VSync only holds for the first window of the
process and is lost on every window mode change (pygamine PR #102, its ADR 0013), so the game
never calls `set_vsync()` and the word VSync appears nowhere. The entry equal to the screen's
rate is a plain frame cap marked "(SCREEN)". Possible tearing and real VSync are tracked in
[pygamine #104](https://github.com/vectorviolet/pygamine/issues/104).

## Decision

The owner decided the design (issue #118). Details settled while implementing it:

- **The list:** 30, 60, 90, 120, 144, 165, 240, No limit. A refresh rate that is not in it (75 Hz,
  say) is added in order. The entry equal to the refresh rate is the screen entry and carries the
  mark: "165 (SCREEN)".
- **What is saved:** the stored choice is what the player picked, and a lookup never rewrites
  it. Picking the screen entry saves `"screen"`; any other entry saves its number or
  `"no limit"`. A missing or invalid value (an old settings file, a hand edit, `true`, `0`)
  loads the default.
- **A number picked on another monitor** maps to exactly one entry on this screen, for the
  display and the cap only. A 60 picked on a 144 Hz screen reads "60 (SCREEN)" on a 60 Hz one (there
  is no second "60") and is a plain 60 again back on the 144 Hz one: opening Settings or moving
  the window never turns it into `"screen"`. A number with no entry on this screen (a 75 picked on
  a 75 Hz monitor, now on a 60 Hz one) acts as the default for now and stays in the file until the
  player changes the row. (The first version of the PR converted such a number to `"screen"` and
  lost the pick; the review caught it.)
- **Unknown refresh rate** (SDL reports none, and always on the web): no entry is marked and the
  default is a plain 165. That number is `window.fps` in `config/settings.yaml`, which stays as
  the fallback (and the cap until the settings are read); it must be one of the list's numbers
  (tested). The list itself lives only in `src/app/frame_rate.py`.
- **Re-reading the refresh rate:** at startup, after every window mode change and when Settings
  opens. The engine tells `on_canvas_resized()` only when the canvas *size* changes, and
  fullscreen and borderless share one size, so the game also overrides the three mode setters
  (`set_fullscreen`, `set_borderless_fullscreen`, `set_windowed`), which F11, the Window mode
  row, Reset, a saved mode and a resolution pick all end in. `refresh_rate()` is a cheap SDL call,
  so moving the window to another monitor is picked up without polling.
- **The simulation keeps its fixed tick.** `tests/test_frame_rate.py` plays the same 8 seconds of
  a battle at caps of 30, 60 and no limit and compares the result.
- **Web:** the browser paces the frames and the engine ignores the cap there, so the Frame rate
  row is hidden like Window size (`WEB_HIDDEN_ROW_OBJECTS`), and the rows below the hidden ones
  move up (the web's panel loader shifts them by one pitch each, so there is no gap). Show FPS
  stays.
- **Show FPS:** the engine's measured `fps`, sampled four times a second, text cached until the
  number changes. See below for where it sits.
- **Layout:** DISPLAY grows from four to six rows, which did not fit at the old 100 px pitch
  below the old title. A first try at 76 px looked cramped: each value sat nearer the next
  row's label than its own. The free space between the logo and the Settings title was used
  instead: the title and the tab buttons moved up 70 px (title 280 to 210, tabs 380 to 310) on
  every tab, and every tab's rows moved up the same 70 px, so their distance to the tab buttons
  is unchanged. DISPLAY now uses the GAME tab's 92 px pitch, with its value closer to its own
  label (value box padding 2 instead of 8 px, so the value is 13 px nearer its own label than the
  next one). The last row ends 21 px above Back and Reset at 1920x1080. 92 px fits, so no smaller
  pitch was needed. Tested for both languages, both window sizes and Settings opened from the
  pause menu (`tests/test_settings_layout.py`).

| | English | Turkish (approved by the owner, 2026-12-07) |
|---|---|---|
| Row | FRAME RATE | KARE HIZI |
| Screen entry | 165 (SCREEN) | 165 (EKRAN) |
| No limit | NO LIMIT | SINIRSIZ |
| Toggle | SHOW FPS | FPS GÖSTER |

<table>
<tr>
<td><img src="img/2026-12-07-frame-rate-display-en.png" width="400"><br>DISPLAY, English</td>
<td><img src="img/2026-12-07-frame-rate-display-tr.png" width="400"><br>DISPLAY, Turkish</td>
</tr>
<tr>
<td><img src="img/2026-12-07-settings-game-tab.png" width="400"><br>GAME after the move</td>
<td><img src="img/2026-12-07-settings-audio-tab.png" width="400"><br>AUDIO after the move</td>
</tr>
<tr>
<td><img src="img/2026-12-07-display-web.png" width="400"><br>DISPLAY in the browser build (no Window size or Frame rate row, the rest closed up)</td>
<td></td>
</tr>
</table>

These pictures come from the headless driver, which reports a 60 Hz screen, so its refresh rate
is faked as 165 Hz to show "165 (SCREEN)"; the web one uses the tests' fake page. The FPS
numbers in the corner are real measurements of the software-rendered headless frames (Show FPS is
on), so they are low and vary.

## Where the counter goes

The top-right corner of a battle is taken: the HUD's control panel (menu, start/pause, auto-pause,
keep placing, speed, plane upgrade) fills it from 15 px in. So in a battle the counter sits just
left of that panel, at the same height as its top, and stays put when Tab slides the panel away.
In the menus the corner is free and the counter sits in it (15 px margins). Like the version label it
follows the UI scale (font size and margins), so at 1280x720 it stays level with the top of the
(smaller) control panel. It is drawn above the
HUD and the kill coins, under the pause, victory and game over popups. The F1 panel is also
top-right and prints the frame rate itself, so the counter is not drawn while F1 is on.

<img src="img/2026-12-07-show-fps-battle.png" width="640">

## Rejected alternatives

- **Two settings (a VSync toggle plus a cap):** the owner's call on 2026-11-12, since the cap
  would be grayed out whenever VSync is on.
- **VSync as an entry:** dropped on 2026-12-06, see above.
- **Hiding the counter's frame at the exact corner of a battle:** it would sit under the control
  panel, which is what the issue says to avoid.

## Result

Frame rate checks in a visible window on a 165 Hz screen (a few seconds each, the main menu): caps of 30
and 60 gave 30.0 and 60.0 frames a second by the engine's own `fps`, "No limit" ran as fast as the
machine allowed, and the default capped at 165 (this PC's menu demo draws a little under that
anyway). The scripts that set `_fps` or rely on `window.fps` (`benchmark_frame.py`,
`balance_watch.py`) now use `set_fps_limit()` / `fps_limit`, so the new setting never caps a
benchmark. Tests: `tests/test_frame_rate.py`, plus the web case in `tests/test_web.py`.
