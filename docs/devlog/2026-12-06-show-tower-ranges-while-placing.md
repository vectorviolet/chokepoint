# Show all tower ranges while placing a tower
<!-- index | refs: #225, PR #227 | area: UI, settings -->

**Date:** 2026-12-06 · **Area:** UI, settings · **Issue:** [#225](https://github.com/vectorviolet/chokepoint/issues/225) · **PR:** [#227](https://github.com/vectorviolet/chokepoint/pull/227)

## Context

#132 made "keep the selected tower while buying" a setting, so you could place a new tower
relative to the selected one's range. Since #138 hides the selected tower's info panel while
placing, one range ring is all that setting still shows. The owner decided on 2026-12-06 to
replace it with something that serves the same purpose better: show the range of every tower
while placing one.

## Options

<table>
<tr>
<td><img src="img/225-placing-off.png" width="400"><br>OFF (default): placing a tower shows no ranges but the one under the cursor.</td>
<td><img src="img/225-placing-on.png" width="400"><br>ON: every ground tower shows its range ring, with today's ring look (the heavy cannon's blind spot included).</td>
</tr>
<tr>
<td><img src="img/225-crowded-off.png" width="400"><br>A crowded late-game map (80 towers, 60 enemies), OFF.</td>
<td><img src="img/225-crowded-on.png" width="400"><br>The same map ON: the rings pile up. Clutter like this is #226's question, not this card's.</td>
</tr>
</table>

## Decision

- Picking a tower to buy (button or 1-4) always clears the selected tower; a refused pick changes
  nothing, as before.
- The GAME tab row "Keep selection while buying" becomes "Show tower ranges while placing", in
  the same place, OFF by default, saved, and Reset sets it OFF. English "SHOW TOWER RANGES WHILE
  PLACING", Turkish "YERLEŞTİRİRKEN KULE MENZİLLERİNİ GÖSTER" (the issue's proposal; both fit the
  row, see `225-game-tab-tr.png`). The old saved key `keep_selection_while_buying` is ignored and
  dropped at the next save.
- ON: while a tower is being placed, every ground tower draws the ring a selected tower has today
  (same colors, width and fill). Planes are left out, because their range moves with them. The
  rings go away when the placement ends (purchase or cancel) and stay while "keep placing"
  continues.
- The rings are drawn in a pass of their own after the terrain and before any tower
  (`BattleSimulation._draw_battle`). A ring drawn inside each tower's draw, as a selected
  tower's is, would cover the towers drawn before it.
- A tower that is destroyed while placing shows no ring: towers at 0 HP that the battle has not
  removed yet are skipped, and a removed tower is not in the list any more.

## Rejected alternatives

- Anything against clutter with many towers (a merged area, rings only near the cursor): the
  owner postponed it to #226 (Someday).
- A hotkey to show the rings: not in the issue.

## Result

Both modes, the draw order, planes, a destroyed or sold tower, purchase, cancel and "keep
placing", the saved value, Reset and an old settings file are tested in
`tests/test_placement_ranges.py`.

Frame time, placing a tower with 40 towers (all four types; the planes have no ring) and 30
enemies, 1920x1080, headless, median of 3 runs of 600 frames, ms (budget at 165 Hz: 6.06):

| zoom | setting | mean | worst 1% |
|---|---|---:|---:|
| 1.0 (default) | OFF | 2.66 | 5.97 |
| 1.0 | ON | 2.69 | 6.10 |
| 2.0 (highest) | OFF | 8.55 | 20.51 |
| 2.0 | ON | 9.40 | 23.07 |

At the default zoom the rings cost nothing measurable. At the highest zoom ON adds about 0.85 ms
to the mean, but that scene is already over the budget with the setting OFF (the whole map is
drawn at twice the size); the rings are not what breaks it.
