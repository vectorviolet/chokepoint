"""Spatial grids for targeting: ground towers looking for the nearest enemy,
and tanks looking for the nearest tower.

Comparing every tower with every enemy on every tick is O(towers x enemies)
(see docs/PERFORMANCE.md). Instead, the battle buckets the enemies (and the
towers) into square cells once per tick, and each query looks only at the
cells that can hold an answer.

The answers are exactly the ones the old full scans gave, ties included:

- ``EnemyGrid.nearest_in_range`` returns the enemy with the smallest
  ``(enemy.position - position).length()``, the first one in list order on
  a tie, or None if that smallest length is greater than the range.
  With a minimum range (the heavy cannon's blind spot, issue #11), enemies
  at that length or closer are left out first: the answer is the nearest
  enemy with ``min_radius < length <= radius``. A minimum range of 0 leaves
  nothing out, so the answer is exactly the one above.
- ``TowerGrid.nearest`` returns the targetable tower (``max_hp`` not None
  and not a wreck, asked at each query) with the smallest ``(tower.position - position).length_squared()``, the
  first one in list order on a tie, at any distance.

The cell search uses plain float arithmetic with a safety margin only to
skip what can't be an answer; every remaining candidate is compared with the
same Vector2 call the old scan used, so rounding can't change the choice.

An ``EnemyGrid`` reads its list again when the list's length changes, so
enemies killed (and removed) earlier in the same tick are never picked. It
assumes nothing moves between its building and its queries, so build it once
per tick, before the phase that queries it, and don't keep it past that phase.

A map can hold over a thousand towers, most of them with no enemy anywhere
near (issue #303). Once enough towers with one range have asked, the
``EnemyGrid`` notes for every cell which occupied cells that range can reach
from it, so the towers in all the other cells are answered by one lookup.

Planes outside the map are left out like enemies that aren't there (``is_over_map``).
Towers that can't target planes ask ``EnemyGrid.ground``, a second grid of the other
enemies, made only while planes are on the map.

Towers with HP never move, so the battle keeps one ``TowerGrid`` from tick to
tick and calls ``refresh()`` before each phase that queries it: it is built
again only when the towers themselves changed.
"""

from __future__ import annotations

from functools import lru_cache
from math import floor

from pygame.math import Vector2

from gameplay.combat.shots import is_over_map

CELL_SIZE = 128  # px; two tiles

# Relative slack on squared distances for the float pre-filters: far larger
# than any rounding difference between two ways of computing the same
# distance, far smaller than anything that matters in world pixels.
_SLACK = 1e-9


def _cell(x: float, y: float) -> tuple[int, int]:
    return floor(x / CELL_SIZE), floor(y / CELL_SIZE)


@lru_cache(maxsize=64)  # a handful of tower ranges exist
def _cells_in_reach(reach: float) -> tuple[tuple[int, int], ...]:
    """The offsets from a cell to every cell that holds a point at most
    `reach` away from some point of it."""
    last = int(reach // CELL_SIZE) + 1

    def gap(cells: int) -> int:
        """The least distance on one axis between points `cells` cells apart."""
        return max(0, abs(cells) - 1) * CELL_SIZE

    return tuple(
        (x, y)
        for x in range(-last, last + 1)
        for y in range(-last, last + 1)
        if gap(x) ** 2 + gap(y) ** 2 <= reach * reach
    )


class EnemyGrid:
    """The enemies of one tick, bucketed by position, for ground towers."""

    def __init__(self, enemies: list, the_map=None) -> None:
        """`the_map` (anything with the map's size) tells which planes are over it;
        without one, all count."""
        self.enemies = enemies
        self._map = the_map
        self._count = -1  # built on the first query
        self._cells: dict[tuple[int, int], list] = {}
        # Per range: how many towers have asked, and once that is worth it,
        # each cell's occupied cells in reach (a cell without any is absent).
        self._asked: dict[float, int] = {}
        self._near: dict[float, dict[tuple[int, int], list]] = {}
        self._ids: set[int] | None = None  # of the enemies, once asked for
        # Whether planes are among them (none can join while the grid is in use).
        self.has_planes = True in [enemy.is_flying for enemy in enemies]
        self._ground: EnemyGrid | None = None
        self._ground_count = -1

    @property
    def ground(self) -> EnemyGrid:
        """The grid of the same enemies without the planes, for the towers that can't
        target them: one that they all share, itself when there are no planes."""
        if not self.has_planes:
            return self
        if len(self.enemies) != self._ground_count:
            self._ground_count = len(self.enemies)
            walking = [enemy for enemy in self.enemies if not enemy.is_flying]
            if self._ground is None or len(walking) != len(self._ground.enemies):
                self._ground = EnemyGrid(walking)
        assert self._ground is not None
        return self._ground

    def _sync(self) -> None:
        if len(self.enemies) == self._count:
            return
        self._asked = {}
        self._near = {}
        self._ids = None
        cells: dict[tuple[int, int], list] = {}
        check = self.has_planes and self._map is not None
        for i, enemy in enumerate(self.enemies):
            if check and not is_over_map(enemy, self._map):
                continue
            x, y = enemy.position
            cells.setdefault(_cell(x, y), []).append((i, enemy, x, y))
        self._cells = cells
        self._count = len(self.enemies)

    def nearest_in_range(self, position: Vector2, radius: float, min_radius: float = 0):
        """(enemy, enemy.position - position) for the nearest enemy that is
        within `radius` (inclusive) and outside `min_radius` (exclusive: an
        enemy exactly at `min_radius` is in the blind spot); (None, None)
        if there is none. `min_radius` 0 means no blind spot."""
        if len(self.enemies) != self._count:
            self._sync()
        px, py = position
        buckets: list | None
        near = self._near.get(radius)
        if near is None:
            buckets = self._buckets_around(px, py, radius)
        else:
            buckets = near.get((floor(px / CELL_SIZE), floor(py / CELL_SIZE)))
        if not buckets:
            return None, None
        limit_sq = radius * radius * (1 + _SLACK)
        # Squared distances below this are surely inside the blind spot.
        # -1 when there is none, so nothing is skipped (not even distance 0).
        inner_sq = min_radius * min_radius * (1 - _SLACK) if min_radius > 0 else -1

        best = best_delta = None
        best_len = best_i = 0
        for bucket in buckets:
            for i, enemy, x, y in bucket:
                dx = x - px
                dy = y - py
                dist_sq = dx * dx + dy * dy
                if dist_sq > limit_sq or dist_sq < inner_sq:
                    continue
                delta = enemy.position - position
                length = delta.length()
                if length > radius or (min_radius > 0 and length <= min_radius):
                    continue
                if (
                    best is None
                    or length < best_len
                    or (length == best_len and i < best_i)
                ):
                    best, best_delta, best_len, best_i = enemy, delta, length, i
        return best, best_delta

    def delta_in_range(
        self, enemy, position: Vector2, radius: float, min_radius: float = 0
    ) -> Vector2 | None:
        """enemy.position - position if `enemy` is still in the battle (a plane:
        and over the map) and in the range nearest_in_range() goes by, else None."""
        if len(self.enemies) != self._count:
            self._sync()
        if self._ids is None:
            self._ids = {id(e[1]) for cell in self._cells.values() for e in cell}
        if id(enemy) not in self._ids:
            return None
        delta = enemy.position - position
        length = delta.length()
        if length > radius or (min_radius > 0 and length <= min_radius):
            return None
        return delta

    def _buckets_around(self, px: float, py: float, radius: float) -> list:
        """The occupied cells that a circle of `radius` around (px, py) may
        touch, looked up one by one. Doing that once per occupied cell costs
        about as much as _note_near(), so that many towers asking for one range
        is when the notes start to pay."""
        asked = self._asked.get(radius, 0) + 1
        self._asked[radius] = asked
        if asked > len(self._cells):
            self._note_near(radius)
        reach = radius + 1  # +1 px: covers rounding at the cell borders
        cx0, cy0 = _cell(px - reach, py - reach)
        cx1, cy1 = _cell(px + reach, py + reach)
        cells = self._cells
        return [
            cells[cx, cy]
            for cx in range(cx0, cx1 + 1)
            for cy in range(cy0, cy1 + 1)
            if (cx, cy) in cells
        ]

    def _note_near(self, radius: float) -> None:
        near: dict[tuple[int, int], list] = {}
        offsets = _cells_in_reach(radius + 1)  # +1 px as in _buckets_around()
        for (cx, cy), bucket in self._cells.items():
            for dx, dy in offsets:
                near.setdefault((cx + dx, cy + dy), []).append(bucket)
        self._near[radius] = near


class TowerGrid:
    """The targetable towers, bucketed by position, for tanks.
    Towers without HP (planes: ``max_hp`` is None) are left out. A wreck is
    skipped by each query, so one wrecked in the middle of a tick stops being a
    target at once."""

    def __init__(self, towers: list) -> None:
        self.towers = towers
        self._count = -1  # built on the first query
        self._members: list = []  # the towers it was built from
        self._cells: dict[tuple[int, int], list] = {}
        self._bounds = (0, 0, -1, -1)

    def refresh(self) -> None:
        """Before a new tick's queries: look at the list again. It is read, and
        the grid built again if it holds other towers, on the first query."""
        self._count = -1

    def _sync(self) -> None:
        if len(self.towers) == self._count:
            return
        self._count = len(self.towers)
        if self._members == self.towers:  # the same objects in the same order
            return
        self._members = list(self.towers)
        cells: dict[tuple[int, int], list] = {}
        index = 0
        for tower in self.towers:
            if tower.max_hp is None:
                continue
            x, y = tower.position
            cells.setdefault(_cell(x, y), []).append((index, tower))
            index += 1
        self._cells = cells
        if cells:
            xs = [c[0] for c in cells]
            ys = [c[1] for c in cells]
            self._bounds = (min(xs), min(ys), max(xs), max(ys))

    def nearest(self, position: Vector2) -> tuple:
        """(tower, squared distance) for the nearest targetable tower at any
        distance, or (None, 0) if there is none."""
        self._sync()
        cells = self._cells
        if not cells:
            return (None, 0)
        cx, cy = _cell(*position)
        min_x, min_y, max_x, max_y = self._bounds
        last_ring = max(cx - min_x, max_x - cx, cy - min_y, max_y - cy)

        best = None
        best_sq = best_i = 0
        for ring in range(last_ring + 1):
            for key in _ring_cells(cx, cy, ring):
                bucket = cells.get(key)
                if bucket is None:
                    continue
                for i, tower in bucket:
                    if tower.is_destroyed():
                        continue
                    dist_sq = (tower.position - position).length_squared()
                    if (
                        best is None
                        or dist_sq < best_sq
                        or (dist_sq == best_sq and i < best_i)
                    ):
                        best, best_sq, best_i = tower, dist_sq, i
            # Every cell not searched yet is more than `ring` whole cells
            # away, so nothing in it can be as close as `best`.
            gap = ring * CELL_SIZE
            if best is not None and best_sq < gap * gap * (1 - _SLACK):
                break
        return (best, best_sq)


def _ring_cells(cx: int, cy: int, ring: int):
    """The cells exactly `ring` cells away (Chebyshev) from (cx, cy)."""
    if ring == 0:
        yield (cx, cy)
        return
    for x in range(cx - ring, cx + ring + 1):
        yield (x, cy - ring)
        yield (x, cy + ring)
    for y in range(cy - ring + 1, cy + ring):
        yield (cx - ring, y)
        yield (cx + ring, y)
