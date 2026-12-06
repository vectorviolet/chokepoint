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
  row). The old saved key `keep_selection_while_buying` is ignored and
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

The GAME tab row, English and Turkish:

<table>
<tr>
<td><img src="img/225-game-tab-en.png" width="400"></td>
<td><img src="img/225-game-tab-tr.png" width="400"></td>
</tr>
</table>

## Rejected alternatives

- Anything against clutter with many towers (a merged area, rings only near the cursor): the
  owner postponed it to #226 (Someday).
- A hotkey to show the rings: not in the issue.

## Result

Both modes, the draw order, planes, a destroyed or sold tower, purchase, cancel and "keep
placing", the saved value, Reset and an old settings file are tested in
`tests/test_placement_ranges.py`.

Frame time, placing a tower with 40 towers (mixed types and levels, so all six ground rings are
in use; the planes have no ring) and 30 enemies, 1920x1080, headless, median of 3 runs of 600
frames, mean / worst 1% in ms (budget at 165 Hz: 6.06). Measured with a temporary script built
on `benchmark_load.LoadScenario` with the ground towers' levels mixed (the repo's scenes put
every ground tower at max level, which uses only three ring sizes and hides the problem below).

| zoom | OFF | ON, first version | ON, with the bigger ring cache |
|---|---|---|---|
| 1.0 (default) | 2.67 / 5.79 | 2.61 / 5.54 | 2.93 / 6.13 (OFF in the same run: 2.82 / 5.98) |
| 1.6 | 5.45 / 13.06 | 5.82 / 14.82 | 5.77 / 13.62 (OFF: 6.34 / 13.84) |
| 1.8 | 7.30 / 14.49 | 7.78 / 15.47 | 7.42 / 15.75 (OFF: 6.91 / 13.21) |
| 2.0 (highest) | 8.40 / 15.92 | 12.55 / 23.65 | 8.96 / 22.46 (OFF: 8.98 / 18.45) |

The first version of this feature was found by review to rebuild every ring each frame at zoom
1.8 and above: `ui/range_ring.py` cached 16 MiB, but all six ground type/level rings need 16.1
MiB at 1.8 and 19.9 MiB at 2.0, and the placement cursor's rings (a wider outline, green or
red) are separate entries on top. An LRU cache that is cycled in order evicts each ring just
before it is drawn again, so the rings alone cost 46-56 ms a frame in a worst-case round-robin
and 4 ms more in the full frame above (zoom 2.0). The cache is now 48 MiB, which holds the
worst case at the highest zoom (35.5 MiB: the six ground rings, 19.9 MiB, plus the cursor's ring
of the three ground types in both colors, 15.6 MiB) with room for a longer range; that is also
the most memory the rings can use. `tests/test_placement_ranges.py` counts ring builds at the
highest zoom with every ground type and level on the map and fails if the cache becomes too
small.

With the cache fixed, the rings add no more than about 0.5 ms to the mean at any zoom (the
differences above are within the run-to-run noise of this PC). At the default zoom the frame is
within the budget with the setting on or off. From zoom 1.6 up the frame is already over 6.06
ms with the setting OFF (the map is drawn at that size), so 165 FPS isn't held there either
way; the rings are not what breaks it. Blitting the rings (about 0.15 ms each at zoom 1.6) is
already clipped to the screen by pygame, so skipping offscreen rings would gain nothing.
