# The version in the menus
<!-- index | refs: #212, PR #214 | area: UI -->

**Date:** 2026-11-29 · **Area:** UI · **Issue:** [#212](https://github.com/vectorviolet/chokepoint/issues/212) · **PR:** [#214](https://github.com/vectorviolet/chokepoint/pull/214)

## Context

Players and bug reports had no way to tell which build they were on. pygamine added a shared
version label (its ADR 0007); this adopts it. The same PR bumps pygamine to 78c9e0e, which also
brings the browser helpers, F11 browser fullscreen with a mode label and the private-window
notice (ADR 0006), so the game's own copies of those went away.

## Decision (owner)

- Menus only, never in a battle (the pause menu, victory and game-over popups included).
- `v1.1.0` in a release and the web, `v1.1.0-dev` from source.
- On by default, with a DISPLAY toggle "VERSION LABEL" (Turkish "SÜRÜMÜ GÖSTER") on desktop and web.

| Before | After |
|---|---|
| ![Main menu before](img/212-before-main-menu.png) | ![Main menu after](img/212-after-main-menu.png) |
| ![DISPLAY before](img/212-before-display-tab.png) | ![DISPLAY after](img/212-after-display-tab.png) |

The "before" pictures were taken in the first frames, before the menu demo's map showed. The
"after" ones are taken with the demo running (420 updates).

## Options

The owner settled these before the work: in [pygamine #68](https://github.com/vectorviolet/pygamine/issues/68)
(the engine's label: menus only, `v1.1.0` for releases and `v1.1.0-dev` from source, off by default
in the engine, games opt in) and in #212 (on by default here, with a DISPLAY toggle on desktop and
web). The owner picked the Turkish toggle caption, "SÜRÜMÜ GÖSTER", from two options, and also approved the Turkish private-window notice text (in `config/lang/tr.yaml`).

- **Where it shows:** menus only (chosen) / menus and battles / only on the main menu. Settings
  opened from the pause menu belongs to the battle, so it shows no label either.
- **Default:** on (chosen) / off until a player asks.
- **Release text:** `v1.1.0` and `v1.1.0-dev` from source (chosen) / always plain / the commit hash.

## The label's color

Highrise's play-test found the engine's default (light gray, opacity 110) unreadable on its
menus, and Chokepoint's main menu draws the running demo map behind the label, not a black
screen. Measured on 1920x1080 frames of that map (the average pixel under the label, over 6000
updates): luminance up to 0.17, so only near-white text can reach 4.5:1 (WCAG AA); dark text
can't at all. The engine default came out far below it.

| Engine default | Chokepoint's style |
|---|---|
| ![Engine default](img/212-after-main-menu-corner-engine-default.png) | ![White, full opacity](img/212-after-main-menu-corner.png) |

Chosen: white, opacity 255, in Fira Sans (about 4.8:1 on the brightest frames). It stays small
(16 px at the authored size) and in the corner, so it is still low-key. A test measures the label
against what is really drawn behind it, on the main menu with the demo running and on Settings,
and another one pins that the engine default would fail there. Rejected: the engine default
(unreadable), a dark navy like Highrise's (this map is mid-tone: dark text can't reach 4.5:1),
and a dark backing plate (more chrome than a version number deserves).

## What was done

- The label is small, low-contrast text in the bottom-right corner, in Fira Sans, scaled with the
  UI. `Game.draw()` draws it on menu panels after their objects and never in the game panel.
  It covers no menu button at 1920x1080 or 1280x720 (tested).
- DISPLAY now has four rows. They sit 100 px apart, like the GAME tab, so the new row clears
  Back and Reset.
- The version comes from `pyproject.toml`. `chokepoint.spec` bundles it and `scripts/build_web.py`
  stages it next to `main.py`; a test draws every menu with the label on, so a build without the
  file fails loudly.
- Web: F11 and the Fullscreen row now only request fullscreen from the engine; the row reads
  `window_mode` (the request at once, the browser's state once it settles), so a refusal ends
  as OFF. Kept from the old code: the pause-on-focus-loss latch and the refocus-click swallow
  (#192), the web Fullscreen ON/OFF row and its keyboard order, Reset leaving fullscreen.
- The engine's private-window notice stays on; its text and the F11 mode names are in both
  language files.

## Rejected

- Showing the label only on the main menu: every menu page is a place a bug report starts.
- Showing the label during battles too: the owner wants menus only.
- A generated version file: one more thing to forget; the engine reads `pyproject.toml`.
- Keeping the 110 px row spacing and shrinking the tab: the fourth row would hit Back and Reset.

## Result

The version is visible in every menu and can be switched off; a packaged or web build can't
silently show a wrong number.
