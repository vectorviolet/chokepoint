# Camera controls: WASD and arrow keys, right-drag pan, speed settings
<!-- index | refs: #119, #293, PRs #236, #297 -->

**Date:** 2026-12-08 · **Area:** input, settings · **Issue:** [#119](https://github.com/vectorviolet/chokepoint/issues/119)

## Context

The map is about 1.6 x 2 screens at 1080p and could only be scrolled with the mouse at a screen
edge. pygamine v1.1.0 (already used here) has right-button drag pan in its `Camera`, off by default.
The card asked for Settings > CONTROLS to hold the camera settings, and the owner added a keyboard
camera to it.

## Decisions

All by the owner, in the issue (2026-11-28 and 2026-12-08):

- **Right-drag pan is grab-and-drag:** the map follows the mouse 1:1 (Drag speed 100%), on by
  default here (pygamine keeps it off).
- **No mode choice.** A hold-and-scroll mode (the right button held scrolls toward the cursor, with
  direction arrows, [#211](https://github.com/vectorviolet/chokepoint/issues/211)) was considered and
  moved to Someday: with a map this small, dragging is enough; it makes sense again with bigger maps.
- **The keyboard camera is always on** (W A S D and the arrows), so the earlier "one camera mode must
  stay on" rule and its hint are dropped: the player can't get stuck.
- **Four rows**, each saved and restored by Reset: Edge scroll and Right-drag pan (checkboxes, on),
  Scroll speed and Drag speed (sliders, 25 to 200% in steps of 5, default 100%). Scroll speed sets the
  edge scroll and the keyboard (100% is the old edge-scroll speed, `camera.speed`); the speed rows stay
  usable with their checkbox off.

![CONTROLS in English](img/119-controls-en.png)
![CONTROLS in Turkish](img/119-controls-tr.png)
![Edge scroll off, 150% and 60%](img/119-controls-changed.png)
![CONTROLS in the browser at 960x540](img/119-controls-web.png)

## How it works

- **Keyboard:** each frame the game reads `pygame.key.get_pressed()` instead of tracking key events, so
  a key released while a popup was open, the page changed or the window lost focus can't stay "held".
  Two directions go diagonally at the same total speed, opposite keys cancel, W and Up are not twice
  as fast, and keys held with Ctrl, Alt or the Windows/Command key don't scroll. It works while the run
  is paused or a tower is being placed; it does nothing behind a popup, on the menu pages, without
  window focus or during a right-drag. Edge scroll now also stops behind the victory and game-over
  popups, not only the pause menu. It uses real time like the edge scroll, so the speed doesn't
  depend on the frame rate. The engine has no public "move by", so a step is `center_on(center +
  step / zoom)` from the exact viewport center; edge scroll plus keyboard together never exceed the
  scroll speed on an axis.
- **Right-click versus drag:** a right-button release that ended a drag no longer cancels the placement
  or the selection; a plain right click still does, also when a popup interrupted the drag and the
  button is released later. The camera is given each event's own position (converted like the
  engine's mouse does for a scaled or letterboxed window), not the position read at the start of the
  frame, so a quick press, move and release in one frame is followed too. A press on the HUD
  starts no drag, while a drag that began on the map may pass over it. A press or drag cut short by a
  popup, another page or focus loss is dropped at once, so edge scroll and the keyboard work again
  afterwards and the map doesn't jump.
- **A quick right press is a click (2026-12-29, [#293](https://github.com/vectorviolet/chokepoint/issues/293)):**
  the owner found that a right click didn't cancel a placement while the mouse was moving: 6 px of
  movement already made it a drag. Now a right press that moved is still a click if it was released
  within 200 ms of real time (`RIGHT_CLICK_MAX_MS`) and the cursor never got farther than 80 px on
  the canvas (`RIGHT_CLICK_MAX_PX`) from where the button went down. The farthest point counts, not
  the release, so a quick drag out and back is a drag. The rule is the same for the placement, the
  selection and the air strike's aim. Any longer or farther press is a drag, which pans and cancels
  nothing, and so is one that a popup, another page or a lost focus cut off. The pan a click made is
  undone: the map goes back to where it was when the drag began, so what the keyboard or the edge
  scrolled before that stays. With nothing to cancel, the pan stays. Rejected: time alone (the first
  version; in the owner's play-test a fast drag canceled the tower being bought), and holding the pan
  back for the first 200 ms, which makes every real drag start late and then jump.
- **Sliders:** the slider's 0..1 maps to the percent in one place (`app/camera_settings.py`); the
  head snaps onto the stored step.

## Rejected

- Hold-and-scroll on the right button (above).
- Tracking KEYDOWN/KEYUP for the held keys: releases get lost.
- Cursor art for a drag (the hand/closed-hand idea in the issue): not added in this PR.

## Result

CONTROLS is visible with four rows; W A S D and the arrows scroll; a drag pans without canceling.
Checked in both languages at 80, 100 and 125% UI scale, at 1920x1080 and 1280x720 and in the fake
browser at 960x540 (`tests/test_settings_layout.py`, `tests/test_localization_fit.py`), and the
behavior in `tests/test_camera_controls.py`. Not checked in a real browser: that held keys and the
right-click work in pygbag.
