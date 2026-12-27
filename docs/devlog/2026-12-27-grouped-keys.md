# Grouped camera and tower keys on the KEYS tab
<!-- index | refs: #257, PR #269 | area: UI, controls -->

**Date:** 2026-12-27 · **Area:** UI, controls · **Issue:** [#257](https://github.com/vectorviolet/chokepoint/issues/257) · **PR:** [#269](https://github.com/vectorviolet/chokepoint/pull/269)

## Context

The KEYS tab had a row per action: four for the camera and four for the towers, each with its fixed
alternate (an arrow, a number pad key) and a small lock beside it.

<img src="img/257-before.png" width="640">

## Options

Owner's idea (2026-12-27): group the camera keys and the four tower keys. Both mock-ups put the groups
on the left and the other rows on the right; they differ in how the number pad is shown.

<table>
<tr>
<td><img src="img/257-option-a.png" width="400"><br>A: four number pad keys.</td>
<td><img src="img/257-option-b.png" width="400"><br>B: one <code>NUM 1-4</code> key.</td>
</tr>
</table>

## Decision

By the owner (2026-12-27):

- **Layout B.**
- **No lock icons on fixed keys** (they made the keys wider): gray alone marks them, Esc and F11
  included, and hovering one turns the cursor into a lock that replaces the pointer (`lock.png` of
  Kenney's Cursor Pack, the pack of the other cursors).
- Turkish titles: `KAMERAYI HAREKET ETTİR` and `KULE SATIN AL`.

Choices the issue didn't settle, made by Claude for review:

- A waiting group key shows a yellow `?`; "PRESS A KEY" / "RESERVED KEY" appears beside the group's
  title, so nothing moves.
- The focused or hovered key of a group has a yellow ring; no row is lit for it.
- On this tab the arrows and W/S move by position. Down from the KEYS tab button still goes into the
  page (W), Right from a tab goes to what is beside it, and Down from the tower keys goes to Back.

## Rejected alternatives

- A, four number pad keys: the owner chose B.

## Result

<img src="img/257-keys-en.png" width="640">
<img src="img/257-keys-tr.png" width="640">

A key waiting, and the keyboard focus on a key:

<img src="img/257-keys-waiting.png" width="640">
<img src="img/257-keys-focused.png" width="640">

The lock cursor over a gray key (a hardware cursor isn't part of a capture: it is drawn into this
picture):

<img src="img/257-keys-lock.png" width="640">
