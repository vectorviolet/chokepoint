# Show tower ranges while placing a tower
<!-- index | refs: #225, #226, PR #227 | area: UI, settings -->

**Date:** 2026-12-06 · **Area:** UI, settings · **Issues:** [#225](https://github.com/vectorviolet/chokepoint/issues/225), [#226](https://github.com/vectorviolet/chokepoint/issues/226) · **PR:** [#227](https://github.com/vectorviolet/chokepoint/pull/227)

## Context

#132 made "keep the selected tower while buying" a setting, so you could place a new tower
relative to the selected one's range. Since #138 hides the selected tower's info panel while
placing, one range ring is all that setting still shows. The owner decided on 2026-12-06 to
replace it with something that serves the same purpose better: show the range of every tower
while placing one (#225). With many towers the plain rings stack up, so #226 asked how to keep
that readable. The owner play-tested the plain rings on 2026-12-07 and found them too complex.

## Options

Every ground tower's ring (what the first version of this PR drew), A (one merged area) and B
(outlines of the nearby towers only), on a normal and on a crowded late-game map:

<table>
<tr>
<td><img src="img/225-option-rings-normal.png" width="260"><br>Every ring</td>
<td><img src="img/225-option-area-normal.png" width="260"><br>A: one merged area</td>
<td><img src="img/225-option-nearby-normal.png" width="260"><br>B: nearby outlines</td>
</tr>
<tr>
<td><img src="img/225-option-rings-crowded.png" width="260"><br>Every ring</td>
<td><img src="img/225-option-area-crowded.png" width="260"><br>A: one merged area</td>
<td><img src="img/225-option-nearby-crowded.png" width="260"><br>B: nearby outlines</td>
</tr>
</table>

## Decision

The owner picked **A** on 2026-12-07: the area looks the same with 5 towers or 50, and what it
leaves uncovered stands out. **B** was rejected: it is still a tangle in a dense cluster, it
flickers as the mouse moves (the set of nearby towers changes), and it hides gaps elsewhere on
the map, which is what you want to see when you place a tower.

- Picking a tower to buy (button or 1-4) always clears the selected tower; a refused pick changes
  nothing, as before.
- The GAME tab row "Keep selection while buying" becomes "Show tower ranges while placing", in
  the same place, OFF by default, saved, and Reset sets it OFF. English "SHOW TOWER RANGES WHILE
  PLACING", Turkish "YERLEŞTİRİRKEN KULE MENZİLLERİNİ GÖSTER" (both fit the row). The old saved
  key `keep_selection_while_buying` is ignored and dropped at the next save.
- ON: while a tower is being placed, the ranges of all ground towers are drawn as one area: a
  light white tint (255, 255, 255, 60) that is no stronger where ranges overlap, and one white
  edge about 3 px wide around the outside (255, 255, 255, 220). A heavy cannon's blind spot is a
  gap, with an edge, only where no other tower covers it. Planes are left out, because their
  range moves with them; so is a tower at 0 HP that the battle has not removed yet.
- The tower being placed keeps its green or red ring on top, and a selected tower's ring outside
  placement is unchanged.
- The area goes away when the placement ends (purchase or cancel) and stays while "keep placing"
  continues. It is drawn after the terrain and before any tower, so it never covers a tower.

The GAME tab row, English and Turkish:

<table>
<tr>
<td><img src="img/225-game-tab-en.png" width="400"></td>
<td><img src="img/225-game-tab-tr.png" width="400"></td>
</tr>
</table>

## How it is drawn

`ui/range_area.py` (`RangeArea`). The mockup built the area with pygame masks every frame, which
costs about 10 to 20 ms. So the result is cached as one translucent surface and rebuilt only when
something it depends on changes: a tower is bought, sold, upgraded, destroyed or loaded (the
cache key is every ground tower's position, range and blind spot), the zoom, or the view size.
The surface is in zoomed map pixels and covers the view plus a 20% margin on each side, so
panning moves it without a rebuild and rebuilds only once the view leaves the margin. A rebuild
draws a cached disc mask per tower (bit sets, so overlaps cost nothing, and a blind spot is
covered by another tower's disc on its own), erodes the area by 3 px to get the edge, and
converts both masks to the surface. The blit uses `ALPHA_BLIT` (needed in the browser).

Memory: the surface is 1.96 times the view at 4 bytes a pixel, 15.5 MiB at 1080p, plus at most 4
MiB of disc masks. The ring cache of `range_ring.py` is back at 16 MiB (the first version of
this PR had raised it to 48 MiB for every tower's ring): it now holds only the cursor's ring and
a selected tower's, never more than one of them is drawn in a frame, and the largest ring (the
heavy cannon at the highest zoom) is 5.1 MiB.

## Result

The area at the default zoom and on a crowded map (the OFF pictures are unchanged from before):

<table>
<tr>
<td><img src="img/225-placing-off.png" width="400"><br>OFF</td>
<td><img src="img/225-placing-on.png" width="400"><br>ON</td>
</tr>
<tr>
<td><img src="img/225-crowded-off.png" width="400"><br>OFF, a crowded late-game map</td>
<td><img src="img/225-crowded-on.png" width="400"><br>ON</td>
</tr>
</table>

The setting, the draw order, planes, a destroyed or sold tower, purchase, cancel, "keep placing",
the saved value, Reset and an old settings file are tested in
`tests/test_placement_ranges.py`; the area's pixels (the same tint where ranges overlap, no edge
inside the area, a blind spot a gap only where uncovered) and exactly when it is rebuilt are in
`tests/test_range_area.py`.

Frame time, placing a tower with 40 or 80 towers (mixed types and levels, all ground rings in
use, planes included) and 30 enemies, 1920x1080, headless, median of 3 runs of 600 frames, mean /
worst 1% in ms (budget at 165 Hz: 6.06). Nothing is destroyed during a run. "Pan" moves the
camera 4 px a frame back and forth; "zoom" changes the zoom by 3% every frame between 1.0 and
2.0. Measured with a temporary script built on `benchmark_load.LoadScenario`, not committed.

| towers | camera | OFF | ON |
|---|---|---|---|
| 40 | zoom 1.0, still | 2.57 / 6.30 | 3.02 / 7.00 |
| 40 | zoom 2.0, still | 8.01 / 15.05 | 8.60 / 15.82 |
| 40 | zoomed out, still | 3.59 / 8.57 | 4.56 / 10.23 |
| 40 | zoom 1.0, panning | 2.77 / 7.29 | 3.16 / 8.05 |
| 40 | zoom 2.0, panning | 8.11 / 17.76 | 8.94 / 17.24 |
| 40 | zooming every frame | 31.28 / 54.05 | 42.09 / 97.35 |
| 80 | zoom 1.0, still | 3.88 / 9.69 | 4.83 / 11.88 |
| 80 | zoom 2.0, still | 13.71 / 23.83 | 13.72 / 26.46 |
| 80 | zoomed out, still | 6.10 / 12.51 | 6.53 / 12.46 |
| 80 | zoom 1.0, panning | 4.15 / 10.17 | 4.76 / 10.84 |
| 80 | zoom 2.0, panning | 12.90 / 33.71 | 14.63 / 32.96 |
| 80 | zooming every frame | 34.67 / 83.15 | 37.80 / 76.70 |

One rebuild (a tower bought or sold, a zoom step, a pan past the margin) costs 8 to 15 ms with
the disc masks cached and 10 to 23 ms without (the first one after a zoom change), for 40 to 80
towers at the three zooms. That is a one-frame hitch, not a per-frame cost.

- A still camera: the cached area costs one blit, about 0.5 ms (up to about 1 ms with 80 towers
  at the default zoom).
- Panning: the same, plus a rebuild every 370 px or so of panning at 1080p; about 0.4 to 0.8 ms
  more per frame on average at zoom 1.0 and up to 1.7 ms at zoom 2.0 with 80 towers.
- Zooming: each zoom step rebuilds the area (a mouse wheel notch is one step: one slow frame of
  10 to 23 ms). Zooming every frame costs that on every frame. The game itself is far over the
  budget while zooming every frame (31 to 35 ms with the setting OFF, the scaled images are
  rebuilt each frame), so this is a stress test, not a way anyone zooms.
- From zoom 1.6 up the frame with 40 towers is over 6.06 ms with the setting OFF as well, so
  165 FPS isn't held there with or without the area.

Not done: building the area over several frames or while idle, or drawing the old area scaled
while zooming. The rebuilds are short hitches, not constant cost, and the owner can say if they
show in play.
