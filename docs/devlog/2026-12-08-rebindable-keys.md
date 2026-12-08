# Rebindable keys on a new KEYS settings tab
<!-- index | refs: #129, PR #244 -->

**Date:** 2026-12-08 · **Area:** input, settings · **Issue:** [#129](https://github.com/vectorviolet/chokepoint/issues/129)

## Context

The keys were fixed in code: W A S D, Space, Shift, Tab, U and 1 to 4. The card asked to let the
player change them. pygamine already has an `InputMap` (its ADR 0003) with rebinding, swapping and
saving, so the game only had to declare its actions and show them.

## Decision

By the owner (2026-12-08): a fifth Settings tab, **KEYS**, after CONTROLS, with two columns of seven
rows, all visible at once. Left: Move up / down / left / right, Start / pause, Keep placing, Hide HUD.
Right: Tower 1 to 4, Upgrade planes, Pause menu (Esc) and Fullscreen (F11). The last two and the
arrows (camera) and number pad (towers) are shown dimmed with a small lock: they always work and can't
be changed.

- Click a row, or press Enter or Space on it, and it waits for a key ("PRESS A KEY"); the next key
  binds. Esc, a click elsewhere, a tab change, leaving Settings or losing the window focus cancels.
- A key another action uses asks "Space is used by Start / pause. Swap?" (Yes swaps the two keys;
  Esc is No).
- F11, F1, F2, the locked alternates and Ctrl, Alt, Meta can't be bound: the row says "RESERVED KEY"
  and keeps waiting. F1 and F2 still switch the debug views then, as everywhere.
- Letters outside ASCII (ç, ğ, ı, ö, ş, ü) can be bound like any other.
- Left and right Shift are one key ("SHIFT"); both work.
- Bindings are saved with the other settings; Reset to default resets them. The 1 to 4 badges on the
  tower bar show the player's keys.

![KEYS in English](img/129-keys-en.png)
![KEYS in Turkish](img/129-keys-tr.png)
![A row waiting for a key](img/129-keys-waiting-en.png)
![The swap question in English](img/129-keys-swap-en.png)
![The swap question in Turkish](img/129-keys-swap-tr.png)

## Rejected alternatives

- **The rows on CONTROLS with scrolling:** the tab would need scrolling and the camera settings
  would be pushed out of sight; a tab of its own shows everything at once.
- **Kenney's keyboard icons for the keycaps:** the number pad digits and the Turkish letters are
  missing, so the caps are drawn in code (Fira Sans Bold), with a drawn arrow and padlock; no new
  assets.

## Result

`src/app/key_bindings.py` is the one list of actions and defaults; `KeyRebinder` holds the waiting and
swap state; the hotkeys, the keyboard camera (still `get_pressed()`) and the badges ask `KeyBindings`.
The engine handles Esc and F11 before the game sees them, so `Game.on_exit_request` and a new
`Game.cycle_window_mode` override leave them alone while a row waits. Menu navigation stays fixed.
Tests: `tests/test_key_bindings.py`, `tests/test_keys_tab.py` (layout in both languages, every UI
scale, desktop and the fake browser).
