# Balance: simulated runs

Measurements for issue #70, taken with `scripts/balance_sim.py`, so balance changes (#10, the
owner's call) can be judged by data first and then confirmed by a few playtests. **No balance
number changed for this document.** The full per-wave tables are in
[`docs/balance/report.md`](balance/report.md), with one CSV per strategy next to it.

**Note:** the sections below (Method's speed comparison, Machine, Results and the four observations) describe the waves as
they were before #10. Waves 4 to 6 and 10 to 25 were reworked afterwards (see the
[devlog entry](devlog/2026-11-09-wave-balance.md)), and the starting money and waves 3 to 13 again for
new players (#299, see "New players" below); `docs/balance/` and its charts show the
current waves.

## How to run it

From the repo root:

```bash
uv run python scripts/balance_sim.py                                   # all twelve strategies, 40 waves
uv run python scripts/balance_sim.py --strategy gun_cannon --waves 10  # one strategy, a short run
```

Options: `--strategy` (one of the twelve below; default all), `--waves` (40), `--seed` (70),
`--game-speed` (4, the game's x4; 1 or 2 also work) and `--out` (`docs/balance`, overwritten).

To watch a bot play, `uv run python scripts/balance_sim.py --watch --strategy gun_cannon` opens a
game window and plays that one strategy from wave 1 with the game's screen and HUD, in real time
at `--game-speed` (x4 by default). Space pauses and resumes, + and - change the speed (x1, x2,
x4), F toggles fast-forward and Esc or closing the window quits; the camera scrolls and zooms as in
the game. When the run ends, a summary stays on screen (strategy, waves cleared, lives, money
spent). While the speed stays at `--game-speed`, a watched run plays exactly as the headless one;
changing it with + or - changes each tick's motion and timing, so from then on the run can differ.
A watched run writes no CSV or report and also sends its saves to a temporary folder.

The default run takes **8 to 11 minutes** on the machine below, depending on what else it is
doing: 492 s on a quiet machine, 698 s for the run recorded here (mixed 241 s, gun_spam
218 s, gun_cannon 128 s, missile 86 s, plane_spam 22 s, minimal 2 s). Late waves with hundreds of
towers are the slow part. `tests/test_balance_sim.py` runs 3 waves of one strategy in CI.

Like the smoke test, the script sends every save to a temporary folder and fails if the real
`saves/` changed (a lost run deletes its save, as in the real game).

## Method

- **The real game.** Each strategy plays a fresh run in a real `Game()`: the game's own waves,
  enemy stats and scaling, targeting, tank fire, money, lives and game over. Nothing is drawn; the
  fixed tick (`_tick()`) runs as fast as the CPU allows. The game speed is x4 by default, as a
  player who fast-forwards would play; before #10, a plane_spam run at x1 gave the same result as
  at x4 (died in wave 29; plane ROI 0.09 at both speeds). With the reworked waves it dies in wave
  25 at x4; the x1 comparison was not repeated.
- **Start:** 300 money (200 before #299), 10 lives (`config/settings.yaml`). The victory popup after wave 25 is
  answered with Continue. A run ends after `--waves` waves or when lives reach 0.
- **Bots** (`scripts/balance_bots.py`) look at their money every 0.5 s of game time. Each is an
  opener, then a cycle of steps, played strictly in order: a bot waits (saves up) when it can't
  afford the next step. Purchases go through the game's rules: placement through
  `TowerPlacementController` (only free build tiles, only with the money), upgrades through the
  tower's own upgrade button, the air strike's unlock and levels through the HUD's own rules
  (`AirStrikeControl`). An upgrade goes to the lowest-level tower of its type that is still
  standing, the first bought on a tie. Auto-pause between waves is off.
- **Where to build:** each tower goes on the free build tile that covers the most path within its
  range (outside the cannon's blind spot). "Front" tiles are those right beside the path (tile
  center 0.5 to 1.6 tiles from it), "back" the row behind (1.6 to 3 tiles); when a ring is full,
  any free tile. Destroyed towers free their tile, so the bot rebuilds there.
- **Air strike:** once unlocked, the bot fires it whenever it is ready and the best line it finds
  would hit at least 4 enemies (or all that are left). It tries lines every 15 degrees through the
  tiles of 8 of the enemies, leading them along the path by the time the planes and bombs need
  (`scripts/balance_strike.py`).
- **Seed:** the game has no randomness, so results are deterministic; the seed only breaks ties
  between equally good build tiles. Same seed and options, same files byte for byte (tested).
- **Damage** is enemy HP taken, overkill not counted, credited to the tower whose shot or bomb hit
  (`BaseTower.damage_dealt`, a statistics counter added for this). **Kill money** goes to the
  tower that dealt the killing blow (the existing `money_earned`, as shown in the info panel).
  **ROI** is a tower type's kill money divided by everything spent on that type (purchases,
  rebuilds and upgrades; the air strike's unlock and levels count for planes).

### The strategies

| strategy | plan |
|---|---|
| gun_spam | Rapid guns only, on the best tiles on both sides of the path. |
| gun_cannon | 6 guns, then repeat: gun, gun, heavy cannon in the back row, upgrade a cannon. |
| missile | 6 guns, then repeat: missile, upgrade it to level 2, then to level 3. |
| air_strike | gun_spam's guns; the strike unlocked from wave 10, and from wave 18 a Squadron, Bombs or Cooldown level after every 6 guns. |
| mixed | 6 guns, then repeat: gun, missile, cannon (back), upgrade missile, upgrade cannon, upgrade missile, gun; the strike unlocked from wave 10, and from wave 18 one of its levels after each cycle. |
| cannons | 6 guns, then heavy cannons only (back), each upgraded: nothing but the guns can hit planes. |
| cannons_aa | As cannons, plus level 3 missile launchers beside the enemy planes' line: two in wave 15, then one after every 3 cannons. |
| mixed_aa | As mixed, plus level 3 missile launchers beside the enemy planes' line: two in wave 15, then one after each cycle. |
| minimal | Guns only, bought only from a lost life until a wave passes without one. |
| new_late | A new player who builds late: guns on the best tiles, bought once per wave, 15 s after it began; nothing stands when the first round starts. |
| new_spots | A new player who builds in poor spots: guns as soon as the money allows, on random tiles whose range reaches the path at all. |
| new_both | Both mistakes at once. |

The 6-gun opener is there because the early waves pay very little (wave 1: 24 money) and guns are
the cheapest damage: a first version that opened with missiles or saved for a cannon or plane at
once lost all 10 lives by wave 6 to 9. These are simple, readable plans, not optimal play; a plan
that loses may only mean the plan is poor.

## Machine

| | |
|---|---|
| CPU | 13th Gen Intel Core i7-13620H |
| RAM | 24 GB |
| OS | Windows 11 Education 10.0.26200 |
| Python | CPython 3.13.14 |
| pygame-ce | 2.5.8 (SDL 2.32.10), `SDL_VIDEODRIVER=dummy` |
| Commit | `origin/main` at 94b2dc5 plus this branch |
| Options | `--waves 40 --seed 70 --game-speed 4` |

## Results (2026-11-09)

These runs predate wrecks (#164), when a destroyed tower was removed; see
[the devlog entry](devlog/2026-12-27-tower-wrecks.md) for runs with them.

| strategy | result | lives left | lives lost 1-10 | lost 11-25 | lost 26+ | spent | earned | money left | towers lost | ROI gun | ROI missile | ROI cannon | ROI plane |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gun_spam | died in wave 32 | 0 | 4 | 0 | 6 | 85700 | 133318 | 47818 | 450 | 1.56 |  |  |  |
| gun_cannon | cleared 40 of 40 | 6 | 4 | 0 | 0 | 466440 | 514954 | 48714 | 580 | 0.43 |  | 1.23 |  |
| missile | cleared 40 of 40 | 3 | 7 | 0 | 0 | 510400 | 514711 | 4511 | 176 | 3.56 | 1.01 |  |  |
| plane_spam | died in wave 29 | 0 | 4 | 0 | 6 | 65260 | 69564 | 4504 | 47 | 4.27 |  | 4.26 | 0.09 |
| mixed | cleared 40 of 40 | 6 | 4 | 0 | 0 | 510740 | 514954 | 4414 | 396 | 0.33 | 1.53 | 0.89 | 0.02 |
| minimal | died in wave 12 | 0 | 9 | 1 | 0 | 1700 | 3052 | 1552 | 0 | 1.8 |  |  |  |

Every run that kills everything earns the same total (514,954 by wave 40), since all income is
kill money.

## The four observations

### 1. Waves 1 to 10 almost always cost a few lives: confirmed

Every strategy loses lives early, and only there: 4 lives in waves 4 to 6 for gun_spam,
gun_cannon, plane_spam and mixed (the six-gun start is the same), 7 for missile (3 more in wave
10), 9 for minimal. Even gun_spam, which spends every coin on the cheapest damage the moment it
has it, leaks in waves 4, 5 and 6 (the first fast runners and the denser wave 6).

The cause is money: waves 1 to 10 pay 1,921 in all (wave 1: 24, wave 5: 84), so by wave 4 a
player has about 4 guns and can't buy a fifth in time. Minimal shows the floor: buying only after
a leak, it loses lives in waves 4, 5, 6, 7 and 9, is down to 1 life by wave 10 and dies in wave
12 with 17 guns.

### 2. Waves 10 to 25 are trivial: confirmed

From wave 11 to 25 no strategy that buys normally loses a single life (0 for gun_spam,
gun_cannon, missile, plane_spam and mixed). The income grows from about 700 to 6,400 a wave, and
every build turns it straight into more towers. The guns-plus-cannons build the owner described
(gun_cannon) clears waves 11 to 25 with cannons doing 65% of the damage and guns 35%. Even
minimal, which buys nothing after wave 9 unless it leaks, holds waves 10 and 11 with 17 guns.

### 3. From wave 25, tanks wear down the tower lines: confirmed in part

Tanks (wave 25 on; their HP is 5,600 to 16,000 by then) destroy towers every wave, and more each
wave: gun_cannon loses 9 towers in wave 27, 40 in wave 30 and 36 to 58 a wave from wave 32 on;
mixed 15 in wave 30 and 39 to 64 a wave from wave 36. Guns alone can't answer them: tanks
outrange them (tank range 280 and 320, gun 160), so gun_spam loses 15 to 148 guns a wave from
wave 27 and dies in wave 32 with **47,818 money unspent**, because the map is full (407 build tiles; the obstacles
of #166 took some away).
Planes alone (plane_spam) die in wave 29.

But the builds with cannons or missiles hold to wave 40 without losing a life: they rebuild what
the tanks destroy and spend almost all their income doing it (gun_cannon spends 428,960 in
waves 26 to 40 and ends with 612 towers). So in these runs the late game is an economy drain
rather than a wall that can't be held. Caveat: the bots rebuild within half a second of game
time, on the best tiles, at x4, every time; a player can't, so the pressure in a real run is
higher than here.

### 4. Planes pay for themselves: refuted in these runs

Planes earned 9% (plane_spam) and 2% (mixed) of what was spent on them: plane_spam spent 50,000
on planes and UPG PLANES for 4,513 of kill money; mixed 69,000 for 1,198. They do land damage
(20% of all damage in plane_spam's waves 26 to 29, 3% in mixed's late waves), but a bomb does 100
or 200 damage against enemies with hundreds to thousands of HP, so the towers further down the
path take the killing blow and the money. Planes alone don't hold: plane_spam switched to planes
at wave 20 and died in wave 29, while every ground build with cannons or missiles cleared 40.

Caveat: the bot launches planes at one place (the longest straight) whenever an enemy is on it
ahead of the plane.
A player who times planes on dense groups, or whose towers are weaker so bombs land the last hit
more often, may see more money per plane. The info panel's money earned for a plane shows this
in a playtest.

## The air strike (2026-12-28)

`docs/balance/report.md` holds the current runs. The results and observations above are older:
they were made with the plane bought per flight, and before wrecks.

Numbers: unlock 600; Bombs 800 / 1600 / 3000 (radius 96, 107, 117, 128 px; damage 100, 130, 165,
200); Squadron 1000 / 2000 / 3500 / 5500 / 8000 (formations of 1, 2, 3, 5, 6 and 10 planes);
Cooldown 600 / 1200 / 2400 (45, 39, 33, 27 s).

One launch along the best line over a path full of standing enemies (one every 48 px, total damage):

| Squadron level | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| planes | 1 | 2 | 3 | 5 | 6 | 10 |
| Bombs level 1 | 4,100 | 7,400 | 11,100 | 18,500 | 23,000 | 36,500 |
| Bombs level 4 | 13,400 | 25,800 | 40,200 | 64,000 | 79,800 | 126,600 |

Whole runs of 40 waves (wave 25 is the win). "Level n" holds that formation from the unlock on,
free, while the bot buys the other tracks as usual; "bought" is the bot as it is.

| Squadron | guns: lost in wave | strike kills | share of damage | mixed: lost in wave | strike kills | share of damage |
|---|---:|---:|---:|---:|---:|---:|
| no strike | 23 | 0 | 0% | 37 | 0 | 0% |
| level 1 | 23 | 10 | 8% | 38 | 33 | 7% |
| level 2 | 24 | 63 | 15% | 38 | 68 | 11% |
| level 3 | 24 | 51 | 22% | 38 | 81 | 13% |
| level 4 | 24 | 62 | 23% | 38 | 110 | 19% |
| level 5 | 24 | 92 | 33% | 39 | 225 | 25% |
| level 6 | 25 | 137 | 46% | 40 | 304 | 36% |
| bought | 24 | 83 | 35% | 40 | 293 | 37% |

No level makes a run trivially winning: even two Vs from wave 10 on, a gun-only build falls in
wave 25, the winning wave itself, and the top levels add at most three waves. A player who spends
differently may get more or less from it.

## New players (2026-12-29)

`new_late` and `new_spots` measure the first waves. **The goal, approved by the owner (#299): each
reaches wave 10 with at least 5 of 10 lives.** `new_both` is a harder case outside the goal. The bots
are the yardstick: change the balance to meet the goal, never the bots. They model timing and
placement only, not a wrong choice of tower.

For `new_spots` the seed picks the tiles, so one run says little; try several (`--seed`, with
`--waves 10` a run takes a few seconds). Over 28 seeds (70, 1 to 11, 101 to 116):

| lives | new_late before | new_late now | new_spots before | new_spots now | new_both before | new_both now |
|---|---:|---:|---:|---:|---:|---:|
| 5+ on reaching wave 10 | 28 | 28 | 0 | 28 | 0 | 24 |
| 5+ after clearing wave 10 | 28 | 28 | 0 | 23 | 0 | 12 |
| median after clearing wave 10 | 10 | 10 | lost | 6 | lost | 4 |

Waves 11 to 13 climb evenly from wave 10 to wave 14 (1.5 to 1.7 times the HP each), so a defense still in
poor spots is no longer lost all at once in wave 11: `new_spots` is lost in wave 12 on 2 of the 28 seeds, in 13 on 10
and in 14 on 16. The options compared, and the
effect on the other bots, are in the [devlog entry](devlog/2026-12-29-gentler-first-waves.md).

## Enemy planes (2026-12-31)

Planes come from wave 16 on (#19) and fly straight from the entrance to the exit; cannons and the air
strike can't hit them. Runs of 30 waves with seeds 70, 71 and 72:

| strategy | result | lives after wave 15 / 18 / 20 / 25 / 30 | planes that got through |
|---|---|---|---|
| cannons | lost in wave 19, all seeds | 10 / 3 / - / - / - | all 10 |
| mixed | lost in wave 19, all seeds | 10 / 3 / - / - / - | all 10 |
| mixed_aa | survives, all seeds | 10 / 9 / 9 / 9 / 9 (seed 72: 1) | 1, in wave 16 |
| cannons_aa | survives, all seeds | 10 / 10 / 10 / 10 / 10 | none |

In seed 72 one boss tank got through in wave 30 (8 lives). A build that never answers the planes is
lost three waves after they first come, and two upgraded launchers beside their line, built in the wave
that shows it, are enough of an answer to start with.

The strategies that existed before don't defend against planes, so in the current report every one of them
that gets that far is lost in wave 19. Seed 70, 40 waves, the wave each is lost in:

| | gun_spam | gun_cannon | missile | air_strike | mixed | new_late |
|---|---:|---:|---:|---:|---:|---:|
| the last report (before #306) | 23 | 36 | 37 | 24 | 39 | 23 |
| `main` with #306, no planes | 23 | 36 | 36 | 25 | 39 | 15 |
| with planes | 19 | 19 | 19 | 19 | 19 | 15 |

Up to wave 15 every one of the nine plays exactly as without planes: `new_late`'s fall from 23 to 15 comes
from #306, where towers turn to their enemy before they fire. With launchers on the line, `cannons_aa` is
lost in wave 32 and `mixed_aa` in wave 38.

## Reading the per-wave tables

`docs/balance/report.md` and the CSVs have one row per wave: lives at the end and lost in the
wave, money at the end, earned and spent in the wave, enemies killed and escaped, ground towers
standing and destroyed, damage dealt by each tower type, and each type's ROI so far. The CSVs
add the kill money per type per wave, the totals spent and earned per type and each wave's game
time (`wave_s`).

## Reading the charts

`docs/balance/report.md` opens with four charts (PNGs next to it, drawn by
`scripts/balance_charts.py` from the same run; matplotlib is in the `dev` group). The x axis is
the wave in all of them, each strategy keeps one color, a cross ends the line of a run that was
lost, and the dashed line is wave 25, the win. **Lives left** shows where each strategy leaks;
**income** is the kill money earned per wave; **enemy threat** is the difficulty curve itself, the
total HP a wave spawns after the +25% per wave scaling (the same for every strategy);
**pressure** is that threat divided by all the money spent on towers so far, a proxy for the
defense built: a line that rises means the defense falls behind, one that falls means it is
pulling ahead. A wave where several lines jump up together is a wave that is hard for the money
the player has. In the pre-#10 run in this document that is waves 4 to 6 (lives) and the late tanks
(pressure and towers lost); the current report shows the waves as reworked by #10.
