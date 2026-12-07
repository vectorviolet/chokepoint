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
- **What is saved:** the default screen entry is saved as `"screen"`, not as a number, so it
  follows the player's monitor. Other entries are saved as their number or `"no limit"`.
  A missing or invalid value (an old settings file, a hand edit, `true`, `61`) loads the default.
- **A number that equals another monitor's rate** must map to exactly one entry. A saved 144 on a
  144 Hz screen *is* the screen entry (there is no second "144"), and is saved as `"screen"` from
  then on. On a 165 Hz screen the same 144 is the plain entry. A number saved for a refresh rate
  that is neither in the fixed list nor the current screen's (75 on a 60 Hz screen later) has no
  entry and loads the default.
- **Unknown refresh rate** (SDL reports none, and always on the web): no entry is marked and the
  default is a plain 165. That number is `window.fps` in `config/settings.yaml`, which stays as
  the fallback (and the cap until the settings are read); it must be one of the list's numbers
  (tested). The list itself lives only in `src/app/frame_rate.py`.
- **Re-reading the refresh rate:** at startup, when the window mode changes (the engine calls
  `on_canvas_resized()` after each `set_mode()`) and when Settings opens. `refresh_rate()` is a
  cheap SDL call, so moving the window to another monitor is picked up without polling.
- **The simulation keeps its fixed tick.** `tests/test_frame_rate.py` plays the same 8 seconds of
  a battle at caps of 30, 60 and no limit and compares the result.
- **Web:** the browser paces the frames and the engine ignores the cap there, so the Frame rate
  row is hidden like Window size (`WEB_HIDDEN_ROW_OBJECTS`). Show FPS stays.
- **Show FPS:** the engine's measured `fps`, sampled four times a second, text cached until the
  number changes. See below for where it sits.
- **Layout:** DISPLAY grows from four to six rows. The old 100 px row pitch does not fit six, so
  the rows use the GAME tab's tighter pitch (76 px, value box padding 2 instead of 8 px) and the
  tab still ends above Back and Reset. The other tabs are unchanged.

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
</table>

## Where the counter goes

The top-right corner of a battle is taken: the HUD's control panel (menu, start/pause, auto-pause,
keep placing, speed, plane upgrade) fills it from 15 px in. So in a battle the counter sits just
left of that panel, at the same height as its top, and stays put when Tab slides the panel away.
In the menus the corner is free and the counter sits in it (15 px margins). It is drawn above the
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

Measured in a visible window on a 165 Hz screen (a few seconds each, the main menu): caps of 30
and 60 gave 30.0 and 60.0 frames a second by the engine's own `fps`, "No limit" ran as fast as the
machine allowed, and the default capped at 165 (this PC's menu demo draws a little under that
anyway). The scripts that set `_fps` or rely on `window.fps` (`benchmark_frame.py`,
`balance_watch.py`) now use `set_fps_limit()` / `fps_limit`, so the new setting never caps a
benchmark. Tests: `tests/test_frame_rate.py`, plus the web case in `tests/test_web.py`.
