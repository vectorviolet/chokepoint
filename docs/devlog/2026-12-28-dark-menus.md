# One dark style for the menus and popups
<!-- index | refs: #284, PR #290 | area: UI -->

**Date:** 2026-12-28 · **Area:** UI · **Issue:** [#284](https://github.com/vectorviolet/chokepoint/issues/284) · **PR:** [#290](https://github.com/vectorviolet/chokepoint/pull/290)

## Context

The game had two styles: Settings and the battle's panels were dark and readable, the menus and
popups green buttons, the popups on a green panel. A review of every page found the selected button
the hardest to read (white on light gray, 1.4:1), gray meaning both "selected" and "can't afford",
popup titles at 1.8:1, nothing that told PLAY from EXIT and a Reset that acted at once. The dark
widgets drawn for the [save slots](2026-12-28-save-slots.md) were meant to be reused.

## Options

The owner approved the direction from a mockup over captures
([in the issue](https://github.com/vectorviolet/chokepoint/issues/284)); there was one proposal.

## Decision

The owner approved, on 2026-12-28:

- One dark panel for all popups; a yellow outline for the mouse and the keyboard alike; gray only
  for unavailable.
- One green main button per screen, the green darkened until white text reads on it (5:1).
- Menu order Play, Settings, Credits, Exit; the pause menu's BACK is RESUME.
- Reset to default asks first, with Cancel focused. "BGM VOLUME" is "MUSIC VOLUME".

Choices made by Claude while building it, for review:

- A lit Settings row has the outline; its arrows, slider or checkbox are lighter at most, so one
  thing is outlined. A tab under the mouse or focus has it too, the open one included.
- The battle's control panel buttons keep their pictures; their gray hover is now the outline around
  the button. The tower panel's, obstacle panel's and air strike's lighter hover is unchanged, and so
  are the HUD panels.
- Red is only for destroying: Delete, and Reset in its question. Reset on the page is a dark button.
- Credits' Back moved to where Settings' and Play's are.
- On the KEYS tab's swap question Yes stays the green, focused button.

## Result

Before on the left, after on the right.

<img src="img/284-main.png" width="900"><br>Main menu.
<img src="img/284-pause.png" width="900"><br>Pause menu.
<img src="img/284-gameover.png" width="900"><br>Game over.
<img src="img/284-victory.png" width="900"><br>Victory.
<img src="img/284-reset.png" width="900"><br>Reset to default, which now asks.
<img src="img/284-thanks.png" width="900"><br>The web build's thanks page.
<img src="img/284-credits.png" width="900"><br>Credits.

<img src="img/284-turkish.png" width="900"><br>The pause menu and the question in Turkish.

<img src="img/284-settings-row.png" width="640"><br>A selected Settings row.

## Revisit if

- The pause menu gets icons (#44).
- The HUD is restyled: its green buttons' white captions are below the contrast the rules ask for.
