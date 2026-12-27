# Shots in the air survive Save and Continue
<!-- index | refs: #71, PR #270 | area: Saves -->

**Date:** 2026-12-27 · **Area:** Saves · **Issue:** [#71](https://github.com/vectorviolet/chokepoint/issues/71) · **PR:** [#270](https://github.com/vectorviolet/chokepoint/pull/270)

## Context

Leaving a run and pressing Continue dropped every missile, falling bomb and tank shell. A shot
whose shooter was already gone (a sold tower, a plane that had left the map, a dead tank) was lost
for good.

## Decision

Shots are saved and pick up where they were: same path, same hit, same tick. The format is in
[ADR 0013](../decisions/0013-shots-in-flight-in-the-save.md). Muzzle flashes aren't kept, since
their damage is already dealt. Nothing looks different, so there are no screenshots.

Choices the issue didn't settle, made by Claude for review:

- A shot that can't be restored is skipped with a warning; the rest of the run loads.
- A tower dropped on loading (its cell is now blocked) takes its shots with it. An orphan that
  only updated after that tower is kept.
- A bomb's fall no longer lasts a tick longer or not depending on the game clock.
- After a load every tower, tank and plane waits a full reload, also on Continue in the same
  session. Without that, leaving and continuing would stack shots.

## Rejected alternatives

- Ids for towers in the save, and landing all shots before saving: see the ADR.

## Result

`uv run python scripts/make_playtest_save.py --out saves --shots` writes a paused run with shots in
the air; Continue, then start, and they land.
