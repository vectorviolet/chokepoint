# Turrets, muzzle flashes and smoke as in Kenney's sample
<!-- index | refs: #305, #308, PR #306, PR #309 | area: Feel -->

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

## After the play-test

The owner played this version and asked for two things.

**The turrets wobbled as they turned.** The shifted place was rounded to whole pixels at every step,
and the zoom enlarged that. The shift is now part of the picture, so the turret turns around the
picture's center. Measuring the drawn pixels showed that the game had always wobbled a little: pygame's
rotation puts the turning point half a pixel off for some sizes. That is corrected too. Mean jump of
the turret's body from one 2 degree step to the next, in screen pixels:

| Zoom | Before #305 | Now |
|---|---:|---:|
| 1 | 0.26 | 0.06 to 0.08 |
| 1.5 | 0.61 | 0.27 to 0.44 |
| 2 | 0.51 | 0.06 to 0.10 |

**Missiles should leave from the launcher**, which then shows them gone, and levels 2 and 3 should
launch their two in turn.

| Option | Verdict |
|---|---|
| Missiles start at the tower's center, the launcher always looks full | Rejected: it was so, and looked wrong |
| Both missiles of levels 2 and 3 at once | Rejected by the owner: they should be released in order |
| In turn, twice as often, each with the full damage | Rejected: twice the damage per second |
| In turn, twice as often, each with half the damage | **Chosen** by the owner |

- A missile starts exactly where it lay, along the barrel as drawn, and then flies as before. Only its
  picture turns to the way it flies bit by bit, so there is no jump.
- A slot stays empty for 70% of its own reload. New, upgraded, repaired and loaded launchers are full.
- Levels 1 and 2 have the missiles on top. Level 3 has them underneath: they slide out from under the
  launcher but over the neighbors. (Drawing them under every turret was rejected: they would jump above
  a neighbor's turret on the way.)
- Damage per missile went from 40 / 70 / 120 to 40 / 35 / 60 and the time between launches from
  1,200 / 1,000 / 900 ms to 1,200 / 500 / 450 ms, so damage per second is the same (33.3 / 70 / 133.3).
- The empty launchers are from the same Kenney pack.

![Levels 1 to 3 launching and reloading, and a turning cannon](img/305-launchers.gif)

The balance simulation (three seeds each, before and after) moved by at most one wave: the
missile-only build lost in wave 37, 37 and 37 before and 36, 37 and 36 now, the mixed build in 39, 39
and 39 before and 39, 40 and 39 now. Nothing was tuned for it.

## Towers turn before they fire

In the next play-test the owner saw flashes that came too early: a new tower faces right, and when an
enemy arrived on its left it flashed to the right at once and turned afterwards. Until now firing
never waited for the turning ([#83](2026-11-02-smooth-turret-turning.md)).

![Before and now: an enemy arrives on the left of a gun and a cannon that face right](img/305-wait.gif)

| Option | Verdict |
|---|---|
| Snap the barrel to the enemy at the shot | Rejected: no change in timing, but the turret jumps |
| Only the gun and the cannon wait | Rejected by the owner: all towers should |
| Every tower fires once its barrel points at the enemy | **Chosen** by the owner |

- "Points at" is within 5 degrees. A flash stays on its barrel if the turret turns on meanwhile.
- Waiting alone cost a new player lives: the bot that builds on random tiles had 4.6 of its 10 left
  after wave 10 instead of 6.1 (mean of 20 runs), and lost one run. Turning up to twice as fast didn't
  help. So a tower with nothing in range now follows the nearest enemy up to one tile outside it. That
  brought the bot back to 6.0 lives, with no stats changed (6.2 with the next point).
- The code review found that a tower between two lanes could swing back and forth, as the nearest enemy kept
  changing sides, and hardly fire: down to a fifth of its shots in a test with dense waves on both
  sides. So a tower settles on its target a third of a second before it is loaded, the time half a turn
  took, and keeps it until the shot, unless it dies or leaves the range. In that test towers now fire
  at least 88% of their shots, 93 to 100% on average.
- In whole simulated runs a shot now waits 1 to 2 ms on average (58 ms for the few launchers in
  one of them). Four builds with three seeds each were lost in the same wave as without the waiting,
  except two of the 12 runs, a wave earlier.

## Turning speeds

The owner asked whether all turrets should turn equally fast (540 degrees per second). Now a light gun
snaps around and a heavy cannon swings:

| Tower | Degrees per second | Half a turn |
|---|---:|---:|
| Gun | 720 | 0.25 s |
| Missile launcher | 540 | 0.33 s |
| Cannon | 360 | 0.5 s |

Slower cannons were rejected: at 270 a level 1 cannon between two lanes lost over half of its shots in
the worst case. At these speeds the gun fires 98% of its shots there on average, launchers 96 to 100%
and cannons 94 to 97% (worst case 82%). A tower settles on its target half a turn before it is loaded,
at its own speed. The simulated runs were lost in the same waves as with one speed, and the new
player's bot kept as many lives. The speeds are `turn_rate` in `config/towers.yaml`.

## Settling later

Settling half a turn before the shot had a cost the four compared builds didn't show. The enemy chosen
so early was often no longer the nearest at the shot, so a weak defense let one or two more heavies
through (3 lives each). The balance bot that builds once per wave, late, was lost in wave 15 instead of
23 (#308). Switching off the waiting didn't bring it back; settling later did.

| Settles before it is loaded | Late builder lost in wave | Shots fired between two lanes, mean |
|---|---:|---:|
| Half a turn (#306) | 15 | 94 to 100% |
| A sixth of a turn (60 degrees) | **23** | 89 to 95% |
| Not at all | not lost by wave 16 | 88 to 90% |

The owner chose the later settling: 0.08 s for the gun, 0.11 s for the launcher and 0.17 s for the cannon
(`SETTLE_TURN_DEG` in `ground_tower.py`). In the worst case between two lanes a tower now fires 78% of
its shots. All nine bots were compared with half a turn over three seeds and 30 waves. Besides the late
builder's, four of the 27 runs ended in another wave: three a wave later, and one of the air strike
bot's a wave earlier.

## Sounds

Levels 2 and 3 launch twice as often, so about 8 level 3 launchers were enough to fill the 16 sound
channels, and other sounds were dropped. One sound now plays at most 4 times at once (the owner's
decision): the three kinds of tower shots take at most 12 channels together.

## Result

![Cannons firing and missiles flying, with smoke](img/305-smoke.gif)

Up to the missile change only the picture had changed: runs without missile towers of the old and the new
code, compared tick by tick at x1, x2 and x4, had the same targets, damage, money and shots, and wrote
the same saves. The numbers per turret are in
`src/gameplay/towers/turret_shape.py`, the smoke in `src/ui/shot_smoke.py`. A map full of cannons
draws at least as fast as before #305: the list of sprites is now kept from frame to frame, which pays for the
smoke and the second layer.
