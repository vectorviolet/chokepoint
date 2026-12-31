# Turrets, muzzle flashes and smoke as in Kenney's sample
<!-- index | refs: #305, PR #306 | area: Feel -->

**Date:** 2026-12-31 · **Area:** Feel · **Issue:** [#305](https://github.com/vectorviolet/chokepoint/issues/305) · **PR:** [#306](https://github.com/vectorviolet/chokepoint/pull/306)

## Context

The owner compared the game with the sample picture of Kenney's Tower Defense (Top-Down) pack, whose
sprites it uses. The whole 64 px turret picture was centered on the platform, so the turret's body sat
too far back. The muzzle flash covered the barrel instead of starting at its tip, and the smoke of the
sample was missing.

![Before and after: gun, both cannon levels, the level 3 missile launcher and its missile](img/305-before-after.png)

## Options

| Option | Verdict |
|---|---|
| Move only the flash to the barrel's tip | Rejected: the turrets would still hang off the back of their platforms |
| The level 3 missile launcher as far out as in the sample (24 px) | Rejected: it would swing around the platform as it turns |
| Turrets forward, the launcher halfway, flashes at the tips, smoke | **Chosen** |

![The two rejected options and the chosen one](img/305-options.png)

## Decision

The owner's, from a mock-up:

- The turret's body is centered on its platform and turns around that point: the gun is drawn 4 px
  forward, both cannons 10 px, the level 3 missile launcher 12 px. Missile levels 1 and 2 were
  centered already.
- The flash starts at the barrel's tip: touching it on the gun, 3 px off on the cannons, and twin
  flashes are in line with their barrels.
- A firing cannon leaves a puff of smoke, a flying missile a trail that starts behind its small flame.
- Tanks stay as they are: their gap is already close to the sample's.

Chosen while building it:

- **Layers.** Barrels and flashes now reach over the next tile, where a neighbor's platform would have
  covered them. So all platforms are drawn first, then the turrets, then the smoke and the shots.
- **Smoke on game time.** The other effects run on real time. A trail belongs to a missile that moves
  on game time: this way it is as long at x4 as at x1, and a paused missile keeps it.
- **Limits.** At most 96 puffs (500 ms each) and 480 trail pieces (320 ms each, 30 whole trails). A
  shot past the first limit shows no puff; past the second the oldest piece goes.
- **No randomness.** The smoke's looks come in a fixed order, so it can't change a run.
- "Reduce flashing" leaves the smoke: it is faint and doesn't flash.

## Result

![Cannons firing and missiles flying, with smoke](img/305-smoke.gif)

Only the picture changed: runs of the old and the new code, compared tick by tick at x1, x2 and x4,
had the same targets, damage, money and shots, and wrote the same saves. The numbers per turret are in
`src/gameplay/towers/turret_shape.py`, the smoke in `src/ui/shot_smoke.py`. A map full of cannons
draws as fast as before: the list of sprites is now kept from frame to frame, which pays for the
smoke and the second layer.
