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

- `new_late` hardly suffers: 9 or 10 lives after wave 10. **Being 15 s late alone barely costs this bot a life.**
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
- Waves 3 to 10 (waves 1 and 2 stay as they were; waves 11 to 13 followed later, see below):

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

### Waves 11 to 13, smoothed afterwards

With waves 3 to 10 eased and the rest as it was, wave 11 became a wall: from one bruiser to four and
the first heavy, 2,094 HP to 5,422, and `new_spots` was lost there on 27 of 28 seeds. **The owner
decided to smooth waves 11 to 13 before the play-test; the aim** (even steps in HP from wave 10 to 14, and
more than half of the `new_spots` runs getting past wave 11) **was proposed by Claude, and so were the
numbers.** Both are for the play-test to confirm.

| Wave | Before | After | HP | Pay |
|---:|---|---|---:|---:|
| 11 | 8 grunts, 6 runners, 4 bruisers, 1 heavy | 20 grunts, 6 runners, 1 bruiser | 5,422 → 3,112 | 976 → 588 |
| 12 | 8 grunts, 7 runners, 5 bruisers, 2 heavies | 26 grunts, 11 runners, 1 bruiser | 8,192 → 4,816 | 1,466 → 902 |
| 13 | 8 grunts, 8 runners, 6 bruisers, 2 heavies | 26 grunts, 14 runners, 2 bruisers, 1 heavy | 9,600 → 8,120 | 1,720 → 1,500 |

Each wave from 11 to 14 now has 1.5 to 1.7 times the HP of the one before. Wave 14 is unchanged.

![Enemy HP per wave, and the wave in which the poor-spots bot is lost, before and after smoothing](img/299-waves-11-to-13.png)

About twenty variants were compared on 8 to 12 seeds. `new_spots` lets nearly every bruiser through (2 lives
each) and arrives with 4 to 10 lives, so the number of bruisers decides where it is lost:

| Bruisers in 11 / 12 / 13 (heavies) | Where `new_spots` is lost |
|---|---|
| 2 / 3 or 4 / 4 to 6 (first heavy in 12 or 13) | wave 12 on every seed: the wall only moves |
| 2 / 2 / 4 (1 in 13) | wave 12 on 7 of 8 |
| 1 / 2 / 3 to 5 (1 in 13) | wave 13 on half to seven eighths of the seeds, the rest in 12 |
| 1 / 1 / 3 or 4 (1 in 13) | wave 13 on 9 or 10 of 12, or on all 8 |
| **1 / 1 / 2 (1 in 13)** | **spread over waves 13 and 14** |

Every variant got the bot past wave 11 on all seeds; the smaller changes only moved the wall to wave 12 or 13, so the
chosen one changes the most of them. Runners and grunts make up the HP, so waves 12 and 13 have more enemies than wave 14 (38 and 43 against 27).

## Rejected alternatives

- **A, B and C:** they don't meet the goal, alone or in the pairs tried (300 coins with either).
- **E:** twice the starting money, and it depends more on the seed.
- **G:** safest for a new player, but the first bruisers would then have been wave 11's four, together
  with the first heavy. One bruiser in wave 10 costs a badly placed defense 2 lives and shows what is coming.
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

Where the badly placed defenses are lost, out of 28 seeds:

| Bot | Old waves | Waves 3 to 10 eased | Waves 11 to 13 smoothed too |
|---|---|---|---|
| `new_spots` | waves 3 to 7 | wave 11: 27, wave 12: 1 | wave 12: 2, wave 13: 10, wave 14: 16 |
| `new_both` | waves 2 to 7 | wave 10: 2, wave 11: 26 | wave 10: 2, 11: 4, 12: 10, 13: 9, 14: 3 |

The full report (seed 70, x4, 40 waves), old numbers → the final ones:

| Bot | Lives after 10 | Money after 10 | Money after 25 | Lost in wave |
|---|---|---|---|---|
| gun_spam | 10 → 10 | 201 → 115 | lost before | 23 → 23 |
| gun_cannon | 10 → 10 | 161 → 175 | 3,026 → 3,288 | 36 → 36 |
| missile | 8 → 10 | 50 → 215 | 3,115 → 3,028 | 36 → 37 |
| air_strike | 10 → 10 | 601 → 515 | lost before | 24 → 24 |
| mixed | 10 → 10 | 161 → 435 | 2,946 → 3,328 | 40 → 39 |
| minimal | 1 → 9 | 161 → 993 | lost before | 11 → 14 |
| new_late | 10 → 10 | 501 → 415 | lost before | 23 → 23 |
| new_spots | lost → 5 | lost → 45 | lost before | 7 → 13 |
| new_both | lost → 3 | lost → 291 | lost before | 7 → 12 |

Smoothing makes waves 11 to 13 pay 1,172 less, so the normal bots have spent 480 to 1,500 less by the end of
wave 14 (seed 70), before against after smoothing:

| Bot | Money after 14 | Towers after 14 | Towers after 25 |
|---|---|---|---|
| gun_spam | 378 → 406 | 80 → 68 | lost before |
| gun_cannon | 1,058 → 366 | 27 → 24 | 227 → 222 |
| missile | 678 → 606 | 13 → 12 | 90 → 88 |
| air_strike | 378 → 706 | 74 → 59 | lost before |
| mixed | 578 → 586 | 20 → 19 | 120 → 114 |

The gap closes by wave 25, and none of gun_cannon, missile and mixed loses a life in waves 11 to 25 (three seeds).

What this doesn't fix, or can't say:

- **A defense still in poor spots is lost by wave 14.** Wave 14 is unchanged and now brings the biggest step in
  enemy types: from 2 bruisers and 1 heavy to 7 and 3, though its HP follows on evenly.
- **Good players are richer in lives, poorer in coins:** about 1,200 coins less by wave 14.
- **The normal bots can't show whether the start is now too easy.** They lost no lives there before
  either (`missile` lost 2). What can be shown is that the player still has to keep building: a bot that
  only spends its starting money, on the best tiles, is lost in wave 10 (before: wave 7).
- The simulator suggests that poor spots cost more than building late; it can't show what happened in the owner's
  run.
- Seed luck matters for `new_spots`: 4 to 10 lives after wave 10. The game speed does not: at x1, four
  seeds end wave 10 with 5 to 8 lives, as at x4.
