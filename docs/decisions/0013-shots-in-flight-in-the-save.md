# 0013. Shots in flight are saved with the run
<!-- index | refs: #71, PR #270 -->

- **Status:** Accepted
- **Date:** 2026-12-27
- **Issues / PRs:** [#71](https://github.com/vectorviolet/chokepoint/issues/71), [PR #270](https://github.com/vectorviolet/chokepoint/pull/270)

## Context

A save kept towers, enemies and the wave, but no shots: after Continue every missile, falling bomb
and tank shell was gone. Since [ADR 0003](0003-shots-outlive-their-source.md) a shot can also
outlive its shooter, so there is no shooter left to "fire again". Saves are read by every later
version and, the other way round, a player may open a new save with an older build.

A shot holds object references (its target, its shooter, the tower an orphan updates after), and
towers have no id. On load, towers on cells the map now blocks are dropped, and two planes can
stand on the same cell.

Options for naming a tower: a new id in every `towers` entry (changes the existing bytes), its
row and column (not unique for planes), or its place in the saved `towers` list.

## Decision

- A save gets one new top-level key, `shots`, after the other four, and **only when there is a shot
  to save**. The other parts are written as before.
- It holds missiles, bombs and tank shells (`outlives_source`), one flat list in update order.
  Muzzle flashes aren't saved: an instant hit's damage is dealt in the tick the flash appears, so
  no save can fall between.
- Enemies are named by their id, towers by their place in the saved `towers` list. An orphan has
  `"tower": null` and `"after"` (the tower it updates right after), an orphan shell `"tank": null`.
  A missile whose target is already gone has `"target": null` and flies to `"target_position"`.
- A shot stores what it captured when fired (damage, a bomb's radius, a missile's level) and how
  far it has come (position, velocity, a bomb's time falling, not the game clock).
- Each shot class has `to_save()` / `restore()`; `app/shot_save.py` adds and resolves the shooter.
- A departed shooter is restored as a new object that is on no list. It takes the credit that
  nothing shows any more; kill money is paid to the player as always.
- A shell whose target was sold or wrecked isn't saved (it would only vanish on the next tick).
- An entry that can't be restored is skipped with a warning. It never stops the load.
- A bomb's fall now ends within a microsecond of `FALL_DURATION_MS`. At x1 the fall is exactly 99
  ticks, and float sums of game time made it 99 or 100 depending on the clock; a restored bomb, on
  another clock, could land a tick off.

## Consequences

- After Continue a shot takes the same path and hits on the same tick.
- Older versions read the four keys they know and ignore `shots`; saving there drops it.
- Saves without the key load as before.
- A new kind of shot that outlives its source needs `save_kind`, `to_save()` / `restore()` and a
  restorer in `app/shot_save.py`.
- Reload times are still not saved. A load starts a full one for every ground tower, tank and
  plane, also on Continue in the same session, where game time runs on: otherwise each would fire
  at once beside its restored shot. New shots can therefore come at other moments than without the
  save. Barrel angles aren't saved either.

## Alternatives considered

- **Tower ids in the save:** needs a new field in every tower entry for something only the shots
  read.
- **Land every shot before saving:** changes the run at the moment the player leaves it.
- **Keep not saving them:** a tank's shell or a falling bomb disappears on Continue.
