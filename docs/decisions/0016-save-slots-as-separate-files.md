# 0016. Save slots are separate files; slot 1 is the old save
<!-- index | refs: #22, PR #286 -->

- **Status:** Accepted
- **Date:** 2026-12-28
- **Issues / PRs:** [#22](https://github.com/vectorviolet/chokepoint/issues/22), [PR #286](https://github.com/vectorviolet/chokepoint/pull/286)

## Context

The game kept one run, in `save.json`. #22 asks for several slots, each showing its wave and date,
and for existing saves to move to slot 1. Losing a player's save is the worst thing this change
could do. The save had no date in it, and the browser build has no files (`localStorage`).

## Decision

- **Three slots, one `SaveStore` each** (`app/save_slots.py`). Slot 1 is `save.json`, as before;
  slots 2 and 3 are `save_2.json` and `save_3.json`. The browser's keys follow the same names.
- **Nothing is migrated.** The old save already is slot 1.
- **A save records when it was written** (`saved_at`, local time, ISO 8601, the last key). One from
  before shows its file's modification date; in the browser there is none, so no date.
- **A broken file** (not readable as a run) is never selected for a run, so nothing saves over it.
  Only an explicit delete removes it.
- Every run starts or continues through `SaveSlots.select()`. A lost run deletes only that slot.

## Rejected alternatives

- **One file holding all slots.** A single bad write or a damaged file would take every run with it,
  and it needs a migration step that rewrites the player's save.
- **Renaming `save.json` to `save_1.json`.** A move that can fail or be interrupted, for tidiness
  only, and an older version of the game would no longer find the run.
- **The file's modification time as the only date.** The browser has none, and copying a save would
  change it.

## Consequences

An older version of the game still opens slot 1 (and ignores `saved_at`); it doesn't see slots 2
and 3. Changing the number of slots is `SLOT_COUNT` plus the page's cards.
