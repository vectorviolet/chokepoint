# Destroyed towers become wrecks you can repair or sell
<!-- index | refs: #164, PR #265 | area: Gameplay -->

**Date:** 2026-12-27 · **Area:** Gameplay · **Issue:** [#164](https://github.com/vectorviolet/chokepoint/issues/164) · **PR:** [#265](https://github.com/vectorviolet/chokepoint/pull/265)

## Context

A tower whose HP reached 0 was removed: it exploded, left rubble that faded, and everything spent
on it was gone. Late in a run tanks do that every wave, and the answer was to buy and place the
same towers again, one by one. The owner's idea: the turret goes, the base stays, and it can be
repaired for less than a new tower, or sold.

<table>
<tr>
<td><img src="img/164-before-standing.png" width="400"><br>A standing tower (before this change).</td>
<td><img src="img/164-before-destroyed.png" width="400"><br>Before: destroyed, it left rubble that faded.</td>
</tr>
<tr>
<td><img src="img/164-after-wreck.png" width="400"><br>Now: a wreck, the base alone on its tile.</td>
<td><img src="img/164-wreck-buttons.png" width="400"><br>Selected: repair (the wrench) and sell.</td>
</tr>
</table>

## Decision

Chosen by the owner:

- A destroyed tower becomes a wreck: its base only, it doesn't attack, it can be repaired or sold.
- Only wrecks can be repaired. A damaged, working tower is unchanged.
- Repair costs 50% of everything spent on the tower, a wreck sells for 30% (a working tower
  still for 70%), and repair works at any time, also during a wave.
- The wrench is Kenney's Tower Defense tile (`towerDefense_tile016`).
- A Repair all button with a keyboard shortcut.

Proposed by Claude, go-ahead by the owner (final look at the play-test):

- Tanks ignore wrecks. The explosion stays; the rubble goes, since the base marks the spot.
- Repair all sits under the plane upgrade with the total price below it, takes the cheapest wrecks
  first when the money isn't enough for all, is grayed when it can't repair any, and its key is R
  (an eighth row in the left column of Settings > KEYS).

The prices: selling a wreck and buying the tower again costs 70% of it, so repairing (50%) is
always cheaper; repairing a wreck only to sell it returns 70% − 50% = 20%, less than the wreck's
30%, so that is no trick either.

| Tower | Spent | Repair | Sell as a wreck | Sell standing |
|---|---:|---:|---:|---:|
| Rapid gun | $100 | $50 | $30 | $70 |
| Homing missile 1 / 2 / 3 | $160 / $500 / $1,100 | $80 / $250 / $550 | $48 / $150 / $330 | $112 / $350 / $770 |
| Heavy cannon 1 / 2 | $280 / $840 | $140 / $420 | $84 / $252 | $196 / $588 |

Choices the issue didn't settle, made by Claude for review:

- A shell already flying at a tower that falls is dropped, also if the tower is repaired before
  the shell arrives.
- A repaired tower is like a new one: ready to fire, its barrel in the default direction.
- Repair all pays once, so one red "-$N" shows the total.
- A press with nothing to repair is refused like one without the money (denied sound, money flash).
- The menu demo repairs nothing: its wrecks stay until the next run, which now starts when fewer
  than five towers still work.
- A settings file that already uses R keeps its bindings; Repair all then gets T (or the next
  spare letter).
- The wrench tile is faint (20% opaque) with a square frame: the game uses the wrench alone, opaque.

<img src="img/164-battle-wrecks.png" width="640">

The Repair all button follows the money and the wrecks:

<table>
<tr>
<td><img src="img/164-hud-repair-active.png"><br>Affordable.</td>
<td><img src="img/164-hud-repair-unaffordable.png"><br>Not even the cheapest.</td>
<td><img src="img/164-hud-repair-no-wrecks.png"><br>No wreck.</td>
</tr>
</table>

<img src="img/164-keys-tab.png" width="640">

## Balance

Simulated runs of `scripts/balance_sim.py` (40 waves, seed 70), before and after the change, and
after it with Repair all pressed whenever it can repair something (`--repair-all`). The bots never
sell a tower or a wreck.

| Bot | Before | After, no repair | After, Repair all |
|---|---|---|---|
| gun_spam | died in wave 28, $65,955 unspent | died in wave 23, $31,321 unspent | died in wave 28, $106,786 unspent |
| gun_cannon | cleared, 10 lives | died in wave 36 | cleared, 10 lives |
| missile | cleared, 8 lives | died in wave 36 | cleared, 8 lives |
| plane_spam | died in wave 25 | died in wave 25 | died in wave 37 |
| mixed | cleared, 10 lives | died in wave 37 | cleared, 10 lives |
| minimal | died in wave 11 | died in wave 11 | died in wave 11 |

- A wreck holds its tile. A player who neither repairs nor sells can't rebuild there, so ignoring
  wrecks is now much worse than losing a tower was. These bots are that worst case.
- With Repair all, no bot does worse than before and plane_spam lasts 12 waves longer. Money left at
  the end: gun_cannon $483,676 (before $317,446), missile $216,935 (before $76,955), mixed $17,456
  (before $19,406). The late game is easier on money for some builds; whether that is too easy is
  for the play-test.

No config number was changed.

## Rejected alternatives

- Repair priced by the missing HP, and a sale refund scaled by HP (the earlier proposal): the
  owner chose flat shares and wrecks only.
- Repair only between waves: the owner chose any time.

## Revisit if

- The late game gets too easy or too hard with repair (see Balance).
