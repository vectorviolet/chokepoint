# Gentler first waves for new players
<!-- index | refs: #299, PR #301 | area: Gameplay, balance -->

**Date:** 2026-12-29 · **Area:** Gameplay, balance · **Issue:** [#299](https://github.com/vectorviolet/chokepoint/issues/299) · **PR:** [#301](https://github.com/vectorviolet/chokepoint/pull/301)

## Context

Play-testing 1.3.0, the owner lost 9 of 10 lives in the first waves. The simulator's normal bots lose
0 to 2 there, so the start was only safe for a player who already knows where and when to build.

**The goal, approved by the owner:** a simulated new player, who builds late or in poor spots, reaches
wave 10 with at least 5 of 10 lives. Leaks must stay possible, the start must not become trivial for a
good player, and waves after 10 should change as little as possible.

## The new-player bots

Written and committed before any number was changed, and not touched since. All three buy only rapid guns, like
`gun_spam`, so what differs from it is the mistake and nothing else:

| Bot | Mistake | Assumption |
|---|---|---|
| `new_late` | builds late | presses start with nothing built; spends once per wave, 15 s after the wave began; money that comes in later waits for the next wave |
| `new_spots` | builds in poor spots | buys as soon as the money allows, on a random tile (from the seed) whose range reaches the path at all |
| `new_both` | both | a harder case, reported but not part of the goal |

They leave out other mistakes, such as saving up for the wrong tower, never building enough, or not
noticing a leak. On the old numbers, over 28 seeds:

- `new_late` hardly suffers: 9 or 10 lives after wave 10. **Being 15 s late does not explain the owner's run.**
- `new_spots` does worse than the owner: every seed is lost in waves 3 to 7. Where the guns stand
  matters far more than when they are bought.
- `minimal`, which buys only after a leak, was the closest to the owner's run (9 lives lost, seed 70).

## Options

Each was run in a scratch copy of the config; nothing was committed. Lives of `new_spots`, 8 seeds
(70 and 1 to 7) unless noted:

| | Change | `new_spots` |
|---|---|---|
| A | starting money 300, 400 or 500, nothing else | lost in waves 7 to 10 on every seed, even with 500 |
| B | grunts pay 6 or 8 instead of 4 (runners 15 instead of 10) | lost in waves 3 to 9; it also pays more in every later wave with grunts |
| C | 1.5 or 2 s between spawns in waves 1 to 10 | lost in waves 3 to 7, and `new_late` gets worse, down to 4 lives on some seeds |
| D | the new waves below, still 200 coins | 5 or more lives after wave 9 on 13 of 28 seeds; lost in waves 3 to 10 on 11 |
| E | 400 coins; like F, with one more runner in most waves from 5 on | clears wave 10 with 1 to 10 lives; 8 of 16 fresh seeds have 5 or more |
| **F** | **300 coins, and waves 3 to 10 mostly grunts: first runner in wave 6, one bruiser in wave 10** | **clears wave 10 with 4 to 10 lives** |
| G | F without the bruiser in wave 10 | clears wave 10 with 6 to 10 lives |

![Lives left by option for the poor-spots bot, and before and after for four bots](img/299-lives-by-option.png)

*Left: money, pay or spacing alone only delay the loss. Right: the chosen numbers against the old
ones; the lines are the mean of 8 seeds.*

Why money alone fails: a gun that sees little of the path has time for a few shots per enemy. That
kills grunts, but not a bruiser (400 HP in wave 7) or a runner, and each escape also costs its pay, so
the next gun comes later.

## Decision

The owner approved the goal; **the numbers (option F) were chosen by Claude**, for the owner's
play-test to confirm:

- `starting_money` 200 → 300 (three guns).
- Waves 3 to 10 (waves 1 and 2 and everything from wave 11 stay as they were):

| Wave | Before | After | HP | Pay |
|---:|---|---|---:|---:|
| 3 | 8 grunts, 1 runner | 10 grunts | 322 → 300 | 63 → 60 |
| 4 | 9 grunts, 1 runner | 12 grunts | 411 → 420 | 80 → 84 |
| 5 | 7 grunts, 2 runners | 14 grunts | 500 → 560 | 96 → 112 |
| 6 | 9 grunts, 2 runners | 14 grunts, 1 runner | 651 → 753 | 125 → 148 |
| 7 | 7 grunts, 3 runners, 1 bruiser | 17 grunts, 1 runner | 1,161 → 987 | 215 → 195 |
| 8 | 8 grunts, 3 runners, 1 bruiser | 18 grunts, 2 runners | 1,333 → 1,292 | 246 → 252 |
| 9 | 9 grunts, 4 runners, 2 bruisers | 20 grunts, 2 runners | 2,160 → 1,530 | 396 → 300 |
| 10 | 6 grunts, 5 runners, 3 bruisers | 16 grunts, 3 runners, 1 bruiser | 2,840 → 2,094 | 511 → 395 |

The waves pay 186 less in all, which more than takes back the extra 100 coins, so nothing extra is
carried past wave 10. It is the smallest version that met the goal: putting back any one of the
waves 3 to 10 left `new_spots` with fewer than 5 lives after wave 10 on at least half of 12 seeds.

## Rejected alternatives

- **A, B and C:** they don't meet the goal, alone or in the pairs tried (300 coins with either).
- **E:** twice the starting money, and it depends more on the seed.
- **G:** safest for a new player, but the first bruisers would then be wave 11's four, together with
  the first heavy. One bruiser in wave 10 costs a badly placed defense 2 lives and shows what is coming.
- **Pay per wave:** a bonus for the first waves only would need code; the config was enough.

## Result

28 seeds: the 12 used while tuning (70, 1 to 11) and 16 fresh ones (101 to 116).

| Bot | | Before | After |
|---|---|---|---|
| `new_late` | reaches wave 10 with 5+ lives | 28 of 28 | 28 of 28 (always 10) |
| `new_spots` | reaches wave 10 with 5+ lives | 0 of 28 | **28 of 28** (6 to 10, median 8) |
| `new_spots` | still has 5+ after clearing wave 10 | 0 of 28 | 23 of 28 (4 to 10, median 6) |
| `new_both` | reaches wave 10 with 5+ lives | 0 of 28 | 24 of 28 (4 to 10, median 6) |
| `new_both` | still has 5+ after clearing wave 10 | 0 of 28 | 12 of 28; 2 are lost in wave 10 |

The full report (seed 70, x4, 40 waves):

| Bot | Lives after 10 | Money after 10 | Money after 25 | Lost in wave |
|---|---|---|---|---|
| gun_spam | 10 → 10 | 201 → 115 | lost before | 23 → 23 |
| gun_cannon | 10 → 10 | 161 → 175 | 3,026 → 2,860 | 36 → 36 |
| missile | 8 → 10 | 50 → 215 | 3,115 → 3,120 | 36 → 37 |
| air_strike | 10 → 10 | 601 → 515 | lost before | 24 → 24 |
| mixed | 10 → 10 | 161 → 435 | 2,946 → 2,980 | 40 → 40 |
| minimal | 1 → 9 | 161 → 993 | lost before | 11 → 11 |
| new_late | 10 → 10 | 501 → 415 | lost before | 23 → 23 |
| new_spots | lost → 5 | lost → 45 | lost before | 7 → 11 |
| new_both | lost → 3 | lost → 291 | lost before | 7 → 11 |

What this doesn't fix, or can't say:

- **Wave 11 is now the wall.** It is unchanged (4 bruisers and the first heavy, 5,422 HP against wave
  10's 2,094), and `new_spots` is lost there on 27 of 28 seeds and in wave 12 on the other. The first ten waves give a new player
  time to learn; a defense still in poor spots after them loses.
- **The normal bots can't show whether the start is now too easy.** They lost no lives there before
  either (`missile` lost 2). What can be shown is that the player still has to keep building: a bot that
  only spends its starting money, on the best tiles, is lost in wave 10 (before: wave 7), and with two
  more guns in wave 11 (before: wave 8).
- `minimal` now loses 1 life in waves 1 to 10 instead of 9, then (seed 70) the rest in wave 11.
- Seed luck matters for `new_spots`: 4 to 10 lives after wave 10. The game speed does not: at x1, four
  seeds end wave 10 with 5 to 8 lives, as at x4.
