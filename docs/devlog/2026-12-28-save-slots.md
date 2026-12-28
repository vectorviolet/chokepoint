# Three save slots, as dark cards
<!-- index | refs: #22, PR #286 | area: UI, saves -->

**Date:** 2026-12-28 · **Area:** UI, saves · **Issue:** [#22](https://github.com/vectorviolet/chokepoint/issues/22) · **PR:** [#286](https://github.com/vectorviolet/chokepoint/pull/286)

## Context

The game kept one saved run: starting a new game gave it up. The Play page now offers three slots,
each showing its round and date. The storage is in
[ADR 0016](../decisions/0016-save-slots-as-separate-files.md).

<img src="img/22-before.png" width="640"><br>The Play page before.

## Options

Mockups over a capture of the old Play page, in two rounds.

<table>
<tr>
<td><img src="img/22-option-a.png" width="400"><br><b>A, rows:</b> the menu's green buttons, a red X each.</td>
<td><img src="img/22-option-b.png" width="400"><br><b>B, cards:</b> three green cards, a Delete button each.</td>
</tr>
<tr>
<td><img src="img/22-option-c.png" width="400"><br><b>C, panel:</b> rows on a dark panel, worded buttons.</td>
<td></td>
</tr>
</table>

The owner turned all three down on 2026-12-28: cards were fine, but they could be dark, they were
too crowded (the slot names could move out or go), and a Back button as large as the others looks
like one more option.

<table>
<tr>
<td><img src="img/22-option-d1.png" width="400"><br><b>D1:</b> dark cards, no slot names.</td>
<td><img src="img/22-option-d2.png" width="400"><br><b>D2:</b> the same, "SLOT n" above each card.</td>
</tr>
</table>

## Decision

The owner approved **D1** on 2026-12-28.

- The card is the button. A used one continues its run; an empty one starts a new run there.
- Only the round and the date are on a used card. The order left to right tells the slots apart.
- A small bin in the corner deletes, after a question with Cancel focused. Esc cancels.
- Nothing is ever overwritten: with every slot used, one has to be deleted first.
- With every slot empty, PLAY starts a run at once, as before.
- A save that can't be read shows as such and can only be deleted.
- Back is small, where Settings has it.

Choices made by Claude while building it, for review:

- The keyboard focus starts on the run saved last. Left and Right move between cards, Up goes to a
  card's bin and on to the music button, Down to Back.
- "Play again" after a lost or a won run stays in that run's slot.
- The bin is drawn in code (no icon in the game's assets fits).
- The dark card, outline and popup are one module (`ui/dark_widgets.py`), so the other menus can
  take the same look later (#284).

## Result

<img src="img/22-page.png" width="640">

<table>
<tr>
<td><img src="img/22-full-tr.png" width="400"><br>Every slot used, Turkish.</td>
<td><img src="img/22-delete.png" width="400"><br>The delete question.</td>
</tr>
<tr>
<td><img src="img/22-unreadable.png" width="400"><br>A save that can't be read.</td>
<td></td>
</tr>
</table>

## Revisit if

- Players want to start over in a slot without deleting it first.
- Three slots are too few.
