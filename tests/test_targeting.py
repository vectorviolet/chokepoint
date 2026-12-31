"""Grid targeting (gameplay.combat.targeting, issue #40) picks exactly what
the old full scans picked: the same enemy for ground towers and the same
tower for tanks, ties included.

The old algorithms are kept below as reference implementations, copied
from GroundTower._aim_and_fire and Tank._nearest_tower before the grid, and every
test compares the two on seeded random layouts.
"""

import random

import pytest
from pygame.math import Vector2

from gameplay.combat import targeting
from gameplay.combat.tank import Tank
from gameplay.combat.targeting import CELL_SIZE, EnemyGrid, TowerGrid
from gameplay.rotatable_object import turn_toward
from domain.game_state import CANNON_TYPE
from gameplay.towers.ground_tower import (
    AIM_AHEAD_PX,
    TURN_RATE_DEG_PER_S,
    GroundTower,
)
from pygamine import angle_of_delta

RANGES = (160, 192, 224, 256, 288)  # every ground tower range in towers.yaml


# ── reference implementations (the pre-grid code) ─────────────────────────────


def reference_enemy(enemies, position, radius, min_radius=0):
    """GroundTower._aim_and_fire's old choice: the index of the enemy it aimed at,
    or None. With a `min_radius` (the heavy cannon's blind spot, #11),
    enemies at that distance or closer are left out of the same scan first;
    with the default 0 this is the old code unchanged."""
    if min_radius > 0:
        visible = [
            i
            for i, enemy in enumerate(enemies)
            if (enemy.position - position).length() > min_radius
        ]
        index = reference_enemy([enemies[i] for i in visible], position, radius)
        return None if index is None else visible[index]
    if not enemies:
        return None
    distances = [enemy.position - position for enemy in enemies]
    lengths = [d.length() for d in distances]
    nearest_dist = min(lengths)
    nearest_idx = lengths.index(nearest_dist)
    if nearest_dist > radius:
        return None
    return nearest_idx


def reference_tower(towers, position):
    """Tank._nearest_tower's old result: (tower, squared distance)."""
    candidates = [t for t in towers if t.max_hp is not None and not t.is_destroyed()]
    if not candidates:
        return (None, 0)
    best = None
    best_dist = float("inf")
    for t in candidates:
        d = (t.position - position).length_squared()
        if d < best_dist:
            best, best_dist = t, d
    return (best, best_dist)


# ── layouts ──────────────────────────────────────────────────────────────────


class Thing:
    """An enemy or tower: only what targeting reads."""

    def __init__(self, position, max_hp=100, wreck=False):
        self.position = Vector2(position)
        self.max_hp = max_hp
        self.wreck = wreck

    def is_destroyed(self):
        return self.wreck


def random_point(rng):
    """Mostly anywhere on (and a bit off) the map, sometimes on whole
    pixels, cell borders or tile centers, where exact ties happen."""
    kind = rng.random()
    if kind < 0.4:
        return (rng.uniform(-200, 3200), rng.uniform(-200, 2400))
    if kind < 0.6:
        return (rng.randint(-50, 3050), rng.randint(-50, 2200))
    if kind < 0.8:
        return (
            rng.randint(-1, 24) * CELL_SIZE + rng.choice((0, -1e-9, 1e-9)),
            rng.randint(-1, 17) * CELL_SIZE + rng.choice((0, -1e-9, 1e-9)),
        )
    return (rng.randint(0, 46) * 64 + 32, rng.randint(0, 33) * 64 + 32)


def mirrored(rng, center, radius):
    """Points at the same distance from `center` (exact ties), some right
    on the range boundary, some a hair inside or outside it."""
    r = rng.choice((radius, radius - 1e-9, radius + 1e-9, rng.uniform(0, radius)))
    dx, dy = (r, 0) if rng.random() < 0.5 else (r * 0.6, r * 0.8)
    signs = [(1, 1), (-1, 1), (1, -1), (-1, -1)]
    rng.shuffle(signs)
    return [(center.x + sx * dx, center.y + sy * dy) for sx, sy in signs]


def random_layout(rng, center, radius, count):
    points = [random_point(rng) for _ in range(count)]
    for _ in range(rng.randint(0, 3)):
        points += mirrored(rng, center, radius)
    if points and rng.random() < 0.3:  # duplicates of one position
        points += [rng.choice(points)] * rng.randint(1, 3)
    rng.shuffle(points)
    return points


def random_center(rng):
    return Vector2(random_point(rng))


# ── enemies, for ground towers ────────────────────────────────────────────────


@pytest.mark.parametrize("seed", range(40))
def test_enemy_choice_matches_the_full_scan(seed):
    rng = random.Random(seed)
    enemies = []
    grid = EnemyGrid(enemies)
    for _ in range(60):
        center = random_center(rng)
        radius = rng.choice(RANGES)
        enemies[:] = [
            Thing(p) for p in random_layout(rng, center, radius, rng.randint(0, 400))
        ]
        grid = EnemyGrid(enemies)  # a new tick: positions changed

        expected = reference_enemy(enemies, center, radius)
        enemy, delta = grid.nearest_in_range(center, radius)

        if expected is None:
            assert enemy is None and delta is None
        else:
            assert enemy is enemies[expected]
            assert delta == enemies[expected].position - center


@pytest.mark.parametrize("seed", range(20))
def test_one_grid_per_tick_follows_kills(seed):
    """Towers share a tick's grid while kills remove enemies from the list
    between them: each tower still picks what the full scan would."""
    rng = random.Random(1000 + seed)
    center = Vector2(1500, 1000)
    enemies = [
        Thing(p) for p in random_layout(rng, center, 256, 300)
    ]  # enemies spread around a crowded spot
    enemies += [
        Thing((center.x + rng.uniform(-300, 300), center.y + rng.uniform(-300, 300)))
        for _ in range(150)
    ]
    grid = EnemyGrid(enemies)
    for _ in range(80):
        position = center + Vector2(rng.uniform(-400, 400), rng.uniform(-400, 400))
        radius = rng.choice(RANGES)
        expected = reference_enemy(enemies, position, radius)
        enemy, _ = grid.nearest_in_range(position, radius)
        assert enemy is (None if expected is None else enemies[expected])
        for _ in range(rng.randint(0, 3)):  # this tower's shots kill some
            if enemies:
                enemies.remove(rng.choice(enemies))


@pytest.mark.parametrize("seed", range(20))
def test_a_full_map_of_towers_picks_what_the_full_scan_would(seed):
    """Issue #303: once many towers have asked, a grid answers from its notes of
    which cells have enemies in reach. Every range and blind spot, few and many
    enemies, points on cell borders, with kills in between."""
    rng = random.Random(9000 + seed)
    enemies = [Thing(random_point(rng)) for _ in range(rng.choice((1, 3, 9, 30, 200)))]
    grid = EnemyGrid(enemies)
    found = 0
    for asked in range(700):
        position = random_center(rng)
        radius = rng.choice(RANGES)
        min_radius = rng.choice((0, MIN_RANGE))
        if rng.random() < 0.2 and enemies:  # an enemy right on the range's edge
            position = rng.choice(enemies).position + Vector2(radius, 0)
        expected = reference_enemy(enemies, position, radius, min_radius)
        enemy, delta = grid.nearest_in_range(position, radius, min_radius)
        assert enemy is (None if expected is None else enemies[expected])
        if enemy is not None:
            found += 1
            assert delta == enemy.position - position
        if asked % 250 == 249 and len(enemies) > 1:
            assert set(grid._near) == set(RANGES) or len(enemies) > 30
            enemies.remove(rng.choice(enemies))
    assert found


def test_a_lone_enemy_is_looked_up_once_for_a_map_of_towers():
    grid = EnemyGrid([Thing((640, 640))])
    for _ in range(2):
        grid.nearest_in_range(Vector2(640, 700), 288)
    cells = grid._near[288]
    assert (5, 5) in cells and (20, 20) not in cells


def test_equal_distances_pick_the_first_enemy_in_the_list():
    center = Vector2(640, 640)
    enemies = [Thing(center + offset) for offset in ((0, 100), (100, 0), (0, -100))]

    enemy, _ = EnemyGrid(enemies).nearest_in_range(center, 160)

    assert enemy is enemies[0]


def test_an_enemy_exactly_at_range_is_in_range():
    center = Vector2(640, 640)
    enemies = [Thing(center + Vector2(160, 0))]

    enemy, delta = EnemyGrid(enemies).nearest_in_range(center, 160)

    assert enemy is enemies[0]
    assert delta == Vector2(160, 0)


def test_the_nearest_enemy_out_of_range_means_no_target():
    center = Vector2(640, 640)
    enemies = [Thing(center + Vector2(161, 0))]

    assert EnemyGrid(enemies).nearest_in_range(center, 160) == (None, None)


# ── the heavy cannon's blind spot (issue #11) ────────────────────────────────

MIN_RANGE = 96  # the heavy cannon's, in towers.yaml


@pytest.mark.parametrize("seed", range(40))
def test_enemy_choice_with_a_blind_spot_matches_the_full_scan(seed):
    rng = random.Random(5000 + seed)
    for _ in range(60):
        center = random_center(rng)
        radius = rng.choice((256, 288))
        min_radius = rng.choice((MIN_RANGE, rng.uniform(1, radius - 1)))
        points = random_layout(rng, center, radius, rng.randint(0, 400))
        for _ in range(rng.randint(0, 3)):  # ties on the blind spot's edge
            points += mirrored(rng, center, min_radius)
        rng.shuffle(points)
        enemies = [Thing(p) for p in points]

        expected = reference_enemy(enemies, center, radius, min_radius)
        enemy, delta = EnemyGrid(enemies).nearest_in_range(center, radius, min_radius)

        if expected is None:
            assert enemy is None and delta is None
        else:
            assert enemy is enemies[expected]
            assert delta == enemies[expected].position - center


@pytest.mark.parametrize(
    ("distance", "targetable"),
    [
        (MIN_RANGE - 1, False),  # just inside the blind spot
        (MIN_RANGE - 1e-9, False),
        (MIN_RANGE, False),  # on its edge: still blind (exclusive)
        (MIN_RANGE + 1e-9, True),
        (MIN_RANGE + 1, True),  # just outside it
        (256, True),  # the outer edge stays inclusive
        (256 + 1e-9, False),
    ],
)
def test_the_blind_spot_edges(distance, targetable):
    center = Vector2(640, 640)
    enemies = [Thing(center + Vector2(distance, 0))]

    enemy, _ = EnemyGrid(enemies).nearest_in_range(center, 256, MIN_RANGE)

    assert (enemy is enemies[0]) is targetable


def test_the_nearest_enemy_outside_the_blind_spot_is_picked():
    center = Vector2(640, 640)
    enemies = [
        Thing(center + Vector2(0, 50)),  # nearest, but in the blind spot
        Thing(center + Vector2(200, 0)),
        Thing(center + Vector2(0, -120)),
    ]

    enemy, delta = EnemyGrid(enemies).nearest_in_range(center, 256, MIN_RANGE)

    assert enemy is enemies[2]
    assert delta == Vector2(0, -120)


def test_only_enemies_in_the_blind_spot_means_no_target():
    center = Vector2(640, 640)
    enemies = [Thing(center), Thing(center + Vector2(MIN_RANGE, 0))]

    assert EnemyGrid(enemies).nearest_in_range(center, 256, MIN_RANGE) == (
        None,
        None,
    )


def test_no_blind_spot_still_targets_an_enemy_on_the_tower():
    center = Vector2(640, 640)
    enemies = [Thing(center)]

    enemy, _ = EnemyGrid(enemies).nearest_in_range(center, 160)

    assert enemy is enemies[0]


# ── towers, for tanks ─────────────────────────────────────────────────────────


def random_towers(rng, center):
    towers = []
    for p in random_layout(rng, center, rng.choice(RANGES), rng.randint(0, 120)):
        towers.append(
            Thing(
                p,
                max_hp=None if rng.random() < 0.1 else 100,
                wreck=rng.random() < 0.3,
            )
        )
    return towers


@pytest.mark.parametrize("seed", range(40))
def test_tower_choice_matches_the_full_scan(seed):
    rng = random.Random(2000 + seed)
    for _ in range(60):
        center = random_center(rng)
        towers = random_towers(rng, center)

        expected = reference_tower(towers, center)
        result = TowerGrid(towers).nearest(center)

        assert result[0] is expected[0]
        assert result[1] == expected[1]


def test_the_tower_grid_follows_its_list():
    near, far = Thing((100, 100)), Thing((2000, 1500))
    towers = [near, far]
    grid = TowerGrid(towers)
    assert grid.nearest(Vector2(0, 0))[0] is near

    towers.remove(near)

    assert grid.nearest(Vector2(0, 0))[0] is far


def test_a_kept_tower_grid_follows_every_change_after_a_refresh():
    """The battle keeps one grid from tick to tick (#303)."""
    rng = random.Random(4)
    towers = random_towers(rng, Vector2(1500, 1000))
    grid = TowerGrid(towers)
    for _ in range(200):
        change = rng.randrange(4)
        if change == 0 and towers:
            towers.remove(rng.choice(towers))
        elif change == 1:
            towers.insert(rng.randint(0, len(towers)), Thing(random_point(rng)))
        elif change == 2 and towers:  # another tower: the length stays
            towers[rng.randrange(len(towers))] = Thing(random_point(rng))
        grid.refresh()
        center = random_center(rng)
        assert grid.nearest(center) == reference_tower(towers, center)


def test_a_kept_tower_grid_is_not_built_again_for_the_same_towers():
    grid = TowerGrid([Thing((100, 100)), Thing((2000, 1500))])
    grid.nearest(Vector2(0, 0))
    cells = grid._cells
    grid.refresh()
    grid.nearest(Vector2(0, 0))
    assert grid._cells is cells


def test_a_tower_wrecked_or_repaired_after_the_grid_is_built():
    near, far = Thing((100, 100)), Thing((2000, 1500))
    grid = TowerGrid([near, far])
    assert grid.nearest(Vector2(0, 0))[0] is near

    near.wreck = True
    assert grid.nearest(Vector2(0, 0))[0] is far
    far.wreck = True
    assert grid.nearest(Vector2(0, 0))[0] is None
    near.wreck = False
    assert grid.nearest(Vector2(0, 0))[0] is near


def test_planes_alone_are_no_target():
    towers = [Thing((100, 100), max_hp=None)]

    assert TowerGrid(towers).nearest(Vector2(0, 0)) == (None, 0)


# ── the whole battle ──────────────────────────────────────────────────────────


def _reference_work(self, enemies, is_started, enemy_grid=None, elapsed_ms=0.0):
    """The old full-scan targeting. It sets the aim the way the old code
    did, straight from the target's direction, then turns the barrel, which
    has to point at the target before the tower fires."""
    index = aim = None
    if is_started and enemies:
        index = aim = reference_enemy(
            enemies, self.position, self.range, self.min_range
        )
        if index is None:  # an enemy about to arrive
            reach = self.range + AIM_AHEAD_PX
            aim = reference_enemy(enemies, self.position, reach, self.min_range)
    if aim is not None:
        delta = enemies[aim].position - self.position
        if delta.length_squared() != 0:
            self.aim_angle = angle_of_delta(delta)
    self._turn_barrel(elapsed_ms)
    if index is not None and self._is_attack_ready() and self._is_on_target():
        self._shoot(enemies[index])


def _reference_nearest_tower(self, ctx):
    return reference_tower(ctx.towers, self.position)


def _target_id(bullet):
    """Enemies by id, towers by tile: the same in both runs."""
    enemy = getattr(bullet, "target", None)
    if enemy is not None:
        return ("enemy", enemy.id)
    tower = getattr(bullet, "target_tower", None)
    if tower is not None:
        return ("tower", tower.row, tower.col)
    return None


def _snapshot(demo):
    """Everything targeting decides: who each tower and tank aims at (a
    ground tower's aim_angle, the tank's muzzle angle) and shoots at (their
    bullets' targets), and what came of it (HP, kills, positions). Not the
    towers' drawn barrels: turning is cosmetic, tested in
    test_turret_turning.py."""
    return (
        demo.game_state.level,
        [
            (
                e.id,
                e.hp,
                tuple(e.position),
                getattr(e, "_muzzle_angle", None),
                [_target_id(b) for b in getattr(e, "bullets", ())],
            )
            for e in demo.enemies
        ],
        [
            (
                t.tower_type,
                t.row,
                t.col,
                t.hp,
                t.kills,
                tuple(t.position),
                getattr(t, "aim_angle", None),
                [_target_id(b) for b in t.bullets],
            )
            for t in demo.towers
        ],
    )


def _run_demo(tilemap, assets, tower_config, seed, ticks):
    from gameplay.menu_demo import MenuDemo

    random.seed(seed)  # in case anything in a run draws from the global rng
    demo = MenuDemo(tilemap, assets, tower_config, (1280, 720), random.Random(seed))
    snapshots = []
    for tick in range(ticks):
        if tick % 60 == 0:  # the demo's waves have no tanks: send some in
            enemy_type = 5 + (tick // 60) % 2
            demo.enemies.append(
                Tank(10_000 + tick, enemy_type, 10, tilemap.waypoints, assets)
            )
        demo._tick()
        snapshots.append(_snapshot(demo))
    return snapshots


@pytest.mark.slow
@pytest.mark.parametrize("seed", (1, 7))
def test_a_whole_battle_plays_out_exactly_as_before(
    seed, assets, tower_config, monkeypatch
):
    """The menu demo's battle (towers of every type, tanks, planes, kills)
    run tick by tick, once with the grid and once with the old scans: every
    enemy's HP and position and every tower's HP, kills, shots and aim are
    the same on every tick."""
    from gameplay.tilemap import Tilemap

    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    with_grid = _run_demo(tilemap, assets, tower_config, seed, 1500)

    monkeypatch.setattr(GroundTower, "_aim_and_fire", _reference_work)
    monkeypatch.setattr(Tank, "_nearest_tower", _reference_nearest_tower)
    monkeypatch.setattr(targeting.EnemyGrid, "nearest_in_range", None)
    monkeypatch.setattr(targeting.TowerGrid, "nearest", None)
    before = _run_demo(tilemap, assets, tower_config, seed, 1500)

    # The battle did exercise both: towers and tanks shot at something.
    assert any(t[6] for s in before for t in s[2])
    assert any(e[4] for s in before for e in s[1])
    assert with_grid == before


# ── a crowded battle (issue #303) ────────────────────────────────────────────


def _full_scan(self, position, radius, min_radius=0):
    index = reference_enemy(self.enemies, position, radius, min_radius)
    if index is None:
        return None, None
    return self.enemies[index], self.enemies[index].position - position


def _turn_every_tick(self, elapsed_ms):
    """GroundTower._turn_barrel before it skipped a barrel at rest."""
    if self.aim_angle is None:
        return
    max_step = TURN_RATE_DEG_PER_S * elapsed_ms / 1000
    self.barrel_angle = turn_toward(self.barrel_angle, self.aim_angle, max_step)
    self.rotate_to_angle_cached(self.barrel_angle)


def _run_crowd(tilemap, assets, tower_config, ticks):
    """The menu demo's battle with a cannon on every third build tile, and
    towers sold, built, wrecked, repaired and upgraded, pauses and speeds."""
    from gameplay.menu_demo import MenuDemo

    demo = MenuDemo(tilemap, assets, tower_config, (1280, 720), random.Random(3))
    rng = random.Random(8)
    demo.towers.clear()
    free = [
        (row, col)
        for row, cells in enumerate(tilemap.buildable_grid)
        for col, buildable in enumerate(cells)
        if buildable
    ][::3]
    demo.towers += [
        demo._create_tower(CANNON_TYPE, row, col, rng.randint(1, 2))
        for row, col in free
    ]
    blocked = []
    demo._on_tower_positions = blocked.append
    snapshots = []
    for tick in range(ticks):
        state = demo.game_state
        if tick % 60 == 0:
            demo.enemies.append(
                Tank(10_000 + tick, 5 + tick // 60 % 2, 10, tilemap.waypoints, assets)
            )
        if tick % 7 == 0:
            tower = rng.choice([t for t in demo.towers if not t.is_flying])
            action = rng.randrange(4)
            if action == 0:
                index = demo.towers.index(tower)
                demo.towers.remove(tower)
                demo._tower_sold(tower, index)
                demo.towers.append(
                    demo._create_tower(CANNON_TYPE, tower.row, tower.col, 1)
                )
            elif action == 1:
                tower.decrease_hp(10**6, demo)
            elif action == 2:
                tower.repair()
            elif not tower.is_max_level():
                tower.upgrade()
        if tick % 50 == 0:
            state.speed = rng.choice((1, 2, 4))
            state.is_started = rng.random() < 0.9
        demo._tick()
        assert blocked[-1] == {(t.row, t.col) for t in demo.towers if not t.is_flying}
        blocked[-1].clear()  # the owner may change its set: it is its own
        barrels = [
            (t.barrel_angle, t._rotation_key and t._rotation_key[1], t.is_rotated)
            for t in demo.towers
            if not t.is_flying
        ]
        snapshots.append((_snapshot(demo), barrels))
    return snapshots


@pytest.mark.slow
def test_a_crowded_battle_plays_out_exactly_as_before(
    assets, tower_config, monkeypatch
):
    from gameplay.tilemap import Tilemap

    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    now = _run_crowd(tilemap, assets, tower_config, 700)

    monkeypatch.setattr(targeting.EnemyGrid, "nearest_in_range", _full_scan)
    monkeypatch.setattr(targeting.TowerGrid, "nearest", None)
    monkeypatch.setattr(Tank, "_nearest_tower", _reference_nearest_tower)
    monkeypatch.setattr(GroundTower, "_turn_barrel", _turn_every_tick)
    before = _run_crowd(tilemap, assets, tower_config, 700)

    assert any(t[4] for state, _ in before for t in state[2])  # kills
    assert any(e[4] for state, _ in before for e in state[1])  # tanks' shells
    assert now == before
