"""Shots in flight are saved with the run (issue #71): after Continue they do
what they would have done without the save. Each test saves a real Game() mid
flight, loads the file into a second Game() and ticks both side by side,
comparing them until every shot has landed. Saves go to a temporary folder
(conftest)."""

import json
import logging

import pygame
import pytest
from pygame.math import Vector2

from app.game import Game
from gameplay.combat.enemy import Enemy
from gameplay.combat.enemy_factory import create_enemy
from gameplay.combat.projectile import Bomb, LostTarget, MuzzleFlash, Projectile
from gameplay.combat.tank import TankBullet
from gameplay.towers import TowerFactory
from pygamine import angle_of_delta
from util.constants import HALF_TILE, TICK_MS, TILE_SIZE

RAPID, MISSILE, CANNON, PLANE = 1, 2, 3, 4
SOLDIER, TANK = 2, 5
NEVER = 1e12  # a "last fired" time that keeps anything from firing again
MAX_TICKS = 600  # far more than any shot needs to land


@pytest.fixture
def new_game(monkeypatch, fake_ticks):
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    return Game


def started(new_game, speed=1, clock=12345.678) -> Game:
    """A run with no wave spawning, so only what a test places is in it. The
    clock starts far from 0, unlike the loading game's."""
    game = new_game()
    game._start_new_game()
    wm = game.wave_manager
    wm._current_level = game.game_state.level  # its queue stays empty
    game.game_state.is_started = True
    game.game_state.speed = speed
    game.game_state.time_ms = clock
    return game


def spot(game) -> Vector2:
    """A point on the path's first stretch."""
    a, b = game.tilemap.waypoints[:2]
    return a.lerp(b, 0.5)


def build_cells(game, count: int) -> list[tuple[int, int]]:
    """The `count` build tiles nearest spot()."""
    where = spot(game)
    cells = [
        (row, col)
        for row, line in enumerate(game.tilemap.buildable_grid)
        for col, free in enumerate(line)
        if free
    ]
    cells.sort(
        key=lambda rc: where.distance_to(
            (rc[1] * TILE_SIZE + HALF_TILE, rc[0] * TILE_SIZE + HALF_TILE)
        )
    )
    return cells[:count]


def tower(game, tower_type, cell, level=1, loaded=True):
    built = TowerFactory.create(
        tower_type,
        *cell,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
        level=level,
    )
    built.last_reload_time = -NEVER if loaded else NEVER
    game.towers.append(built)
    take_aim(game)
    return built


def take_aim(game) -> None:
    """Every ground tower already points at its nearest enemy, so a loaded one
    fires on the next tick."""
    for t in game.towers:
        if game.enemies and not t.is_flying:
            near = min(game.enemies, key=lambda e: t.position.distance_to(e.position))
            t.barrel_angle = angle_of_delta(near.position - t.position)


def enemy(game, enemy_id, enemy_type=SOLDIER, offset=0, hp=10**6):
    """An enemy walking the first stretch, `offset` px past spot()."""
    made = create_enemy(
        enemy_id,
        enemy_type,
        game.game_state.level,
        game.tilemap.waypoints,
        game.assets,
    )
    ahead = (game.tilemap.waypoints[1] - spot(game)).normalize()
    made.position = spot(game) + ahead * offset
    made.rect.center = made.position
    made.hp = hp
    game.enemies.append(made)
    take_aim(game)
    game.wave_manager._count_all_time = max(game.wave_manager._count_all_time, enemy_id)
    return made


def ahead_of(game, point: Vector2) -> Vector2:
    """Where an enemy at `point` on the first stretch is when a bomb dropped
    now lands (99 ticks at x1)."""
    way = (game.tilemap.waypoints[1] - point).normalize()
    return (
        point
        + way
        * create_enemy(0, SOLDIER, 1, game.tilemap.waypoints, game.assets).mov_speed
        * 99
    )


def plane(game, level=1, behind=36):
    """A plane about to drop a bomb that lands on an enemy now at spot()."""
    where = ahead_of(game, spot(game))
    game.game_state.air_strike.unlocked = True
    game.game_state.plane_level = level  # the strike's Bombs level
    built = tower(game, PLANE, (int(where.y // TILE_SIZE), 0), level=level)
    built.position = Vector2(where.x - behind, where.y)
    built.rect.center = built.position
    built._last_bomb_drop_at = -NEVER
    return built


def hold_fire(game) -> None:
    """Nothing new is fired from here on: only what is in flight plays out."""
    for t in game.towers:
        t.last_reload_time = NEVER
        if t.is_flying:
            t._last_bomb_drop_at = NEVER
    for e in game.enemies:
        if hasattr(e, "_last_fire_time"):
            e._last_fire_time = NEVER


def flying(game) -> list:
    return [s for s in game.shots() if getattr(s, "outlives_source", False)]


def state(game) -> tuple:
    gs = game.game_state
    return (
        gs.money,
        gs.lives,
        [(t.tower_type, t.level, t.hp, t.kills, t.money_earned) for t in game.towers],
        [(e.id, e.hp, tuple(e.position)) for e in game.enemies],
        [(type(s).__name__, tuple(s.position), s.damage) for s in flying(game)],
    )


def reload(new_game, game) -> Game:
    """Saves `game` and loads the file into a new one."""
    game._save_game()
    loaded = new_game()
    loaded._load_game()
    return loaded


def saved(game) -> dict:
    """The saved run, without `saved_at` (the time of writing)."""
    data = json.loads(game.save_store.path.read_text(encoding="utf-8"))
    del data["saved_at"]
    return data


def assert_twins(new_game, game, *, ticks=MAX_TICKS) -> Game:
    """Saves `game` as it is, loads it, and ticks the two until no shot is in
    flight, comparing after every tick. Returns the loaded one."""
    assert flying(game), "nothing in flight: the test proves nothing"
    loaded = reload(new_game, game)
    for one in (game, loaded):
        hold_fire(one)
    assert state(loaded) == state(game)
    for _ in range(ticks):
        game._tick()
        loaded._tick()
        assert state(loaded) == state(game)
        if not flying(game):
            return loaded
    raise AssertionError("a shot never landed")


def tick(game, ticks=1) -> None:
    for _ in range(ticks):
        game._tick()


# ── each shot type ───────────────────────────────────────────────────────────

SPEEDS = pytest.mark.parametrize("speed", [1, 4])


@SPEEDS
@pytest.mark.parametrize("level", [1, 3])
def test_a_missile_lands_as_it_would_have(new_game, speed, level):
    game = started(new_game, speed)
    tower(game, MISSILE, build_cells(game, 4)[3], level=level)
    enemy(game, 1)
    tick(game)
    before = game.enemies[0].hp
    assert_twins(new_game, game)
    assert game.enemies[0].hp < before


@SPEEDS
@pytest.mark.parametrize("kill", [True, False])
def test_a_missiles_kill_is_credited_and_paid(new_game, speed, kill):
    game = started(new_game, speed)
    built = tower(game, MISSILE, build_cells(game, 4)[3])
    enemy(game, 1, hp=1 if kill else 10**6)
    tick(game)
    money = game.game_state.money
    loaded = assert_twins(new_game, game)
    assert built.kills == loaded.towers[0].kills == int(kill)
    assert (loaded.game_state.money > money) is kill


@SPEEDS
def test_a_missile_whose_target_died_flies_to_where_it_was(new_game, speed):
    game = started(new_game, speed)
    tower(game, MISSILE, build_cells(game, 4)[3])
    doomed = enemy(game, 1)
    enemy(game, 2, offset=2000)  # alive elsewhere, so the missile flies on
    tick(game)
    doomed.decrease_hp(doomed.hp, game)
    loaded = reload(new_game, game)
    (missile,) = flying(loaded)
    assert isinstance(missile.target, LostTarget)
    assert missile.target.position == doomed.position
    assert saved(game)["shots"][0]["target"] is None
    assert_twins(new_game, game)


@SPEEDS
def test_a_missile_keeps_the_level_it_was_fired_at(new_game, speed):
    game = started(new_game, speed)
    built = tower(game, MISSILE, build_cells(game, 4)[3])
    enemy(game, 1)
    tick(game)
    built.set_level(3)
    loaded = reload(new_game, game)
    (missile,) = flying(loaded)
    assert (missile.level, missile.damage) == (1, flying(game)[0].damage)
    assert missile.damage < loaded.towers[0].damage
    assert_twins(new_game, game)


@SPEEDS
def test_a_sold_towers_missile_still_lands(new_game, speed):
    game = started(new_game, speed)
    built = tower(game, MISSILE, build_cells(game, 4)[3])
    enemy(game, 1, hp=1)
    tick(game)
    game.towers.remove(built)
    game._tower_sold(built, 0)
    money = game.game_state.money
    loaded = assert_twins(new_game, game)
    assert loaded.game_state.money > money  # the orphan's kill still pays
    assert not loaded.towers


@SPEEDS
@pytest.mark.parametrize("level", [1, 4])
def test_a_bomb_falls_and_lands_on_the_same_tick(new_game, speed, level):
    game = started(new_game, speed)
    plane(game, level)
    enemy(game, 1)
    tick(game, 10)  # part of the fall
    assert any(isinstance(s, Bomb) for s in flying(game))
    before = game.enemies[0].hp
    assert_twins(new_game, game)
    assert game.enemies[0].hp < before


@pytest.mark.parametrize("clock", [0.0, 599.999, 12345.678, 987654.321])
@pytest.mark.parametrize("fallen", [1, 50, 98])
def test_a_bombs_fall_does_not_depend_on_the_clock(new_game, clock, fallen):
    """99 ticks at x1 are exactly FALL_DURATION_MS: float sums of game time
    must not move the landing by a tick."""
    game = started(new_game, clock=clock)
    plane(game)
    enemy(game, 1)
    tick(game, fallen)
    assert_twins(new_game, game)


@SPEEDS
def test_a_departed_planes_bomb_still_lands(new_game, speed):
    game = started(new_game, speed)
    built = plane(game)
    enemy(game, 1, hp=1)
    tick(game, 3)
    game.towers.remove(built)
    game._tower_sold(built, 0)  # as a plane leaving the map is adopted
    loaded = assert_twins(new_game, game)
    assert not loaded.enemies


def tank_fires(game, built, enemy_id=9):
    """A tank in range of `built`, ticked until its shell is in flight."""
    tank = enemy(game, enemy_id, TANK)
    tank._last_fire_time = -NEVER
    tick(game)
    assert any(isinstance(s, TankBullet) for s in tank.bullets)
    return tank


@SPEEDS
def test_a_tanks_shell_hits_as_it_would_have(new_game, speed):
    game = started(new_game, speed)
    built = tower(game, MISSILE, build_cells(game, 8)[7], loaded=False)
    tank_fires(game, built)
    loaded = assert_twins(new_game, game)
    assert loaded.towers[0].hp < loaded.towers[0].max_hp


@SPEEDS
@pytest.mark.parametrize("how", ["killed", "escaped"])
def test_a_departed_tanks_shell_still_hits(new_game, speed, how):
    game = started(new_game, speed)
    built = tower(game, MISSILE, build_cells(game, 8)[7], loaded=False)
    tank = tank_fires(game, built)
    if how == "killed":
        tank.decrease_hp(tank.hp, game)
    else:
        tank.waypoint_index = len(tank.waypoints)
        tick(game)
    assert not game.enemies and flying(game)
    loaded = assert_twins(new_game, game)
    assert saved(game)["shots"][0]["tank"] is None
    assert loaded.towers[0].hp < loaded.towers[0].max_hp


@pytest.mark.parametrize("how", ["sold", "wrecked", "repaired"])
def test_a_shell_that_can_no_longer_hit_is_not_saved(new_game, how):
    game = started(new_game)
    built = tower(game, MISSILE, build_cells(game, 8)[7], loaded=False)
    tank_fires(game, built)
    if how == "sold":
        game.towers.remove(built)
    else:
        built.decrease_hp(built.hp, game)
        if how == "repaired":
            built.repair()
    loaded = reload(new_game, game)
    assert "shots" not in saved(game)
    assert not flying(loaded)
    hold_fire(game)
    tick(game)
    assert not flying(game)  # today: gone on the next tick, having hit nothing


# ── order and references ─────────────────────────────────────────────────────


@SPEEDS
@pytest.mark.parametrize("sold", [0, 1, 2])
def test_the_same_shot_takes_the_kill(new_game, speed, sold):
    """Three missiles race for one enemy with 1 HP, one of them an orphan: the
    update order (orphans in their tower's place) decides the credit."""
    game = started(new_game, speed)
    cell = build_cells(game, 4)[3]
    towers = [tower(game, MISSILE, cell) for _ in range(3)]
    enemy(game, 1, hp=1)
    tick(game)
    gone = towers[sold]
    game.towers.remove(gone)
    game._tower_sold(gone, sold)
    loaded = assert_twins(new_game, game)
    assert [t.kills for t in loaded.towers] == [t.kills for t in game.towers]


def test_orphans_keep_their_order_and_places(new_game):
    game = started(new_game)
    cell = build_cells(game, 4)[3]
    towers = [tower(game, MISSILE, cell) for _ in range(5)]
    enemy(game, 1)
    tick(game)
    for gone in (towers[1], towers[3], towers[0], towers[4]):
        index = game.towers.index(gone)
        game.towers.remove(gone)
        game._tower_sold(gone, index)
    loaded = reload(new_game, game)

    def order(one):
        return [
            (None if o.after is None else one.towers.index(o.after), o.shot.damage)
            for o in one.orphan_tower_shots
        ]

    assert len(order(loaded)) == 4
    assert order(loaded) == order(game)
    assert_twins(new_game, game)


def test_planes_on_one_cell_keep_their_own_bombs(new_game):
    game = started(new_game)
    first, second = plane(game, behind=40), plane(game, behind=200)
    enemy(game, 1)
    tick(game, 3)
    loaded = reload(new_game, game)
    for built, twin in zip((first, second), loaded.towers):
        assert [tuple(b.position) for b in twin.bullets] == [
            tuple(b.position) for b in built.bullets
        ]
    assert_twins(new_game, game)


@SPEEDS
def test_everything_at_once(new_game, speed):
    game = started(new_game, speed)
    cells = build_cells(game, 8)
    missiles = [tower(game, MISSILE, cell, level=2) for cell in cells[:3]]
    target = tower(game, CANNON, cells[7], loaded=False)
    plane(game, 4)
    for i in range(4):
        enemy(game, i + 1, offset=i * 30, hp=60)
    tank_fires(game, target)
    sold = missiles[1]
    index = game.towers.index(sold)
    game.towers.remove(sold)
    game._tower_sold(sold, index)
    kinds = {type(s) for s in flying(game)}
    assert kinds == {Projectile, Bomb, TankBullet}
    assert_twins(new_game, game)


# ── muzzle flashes ───────────────────────────────────────────────────────────


@SPEEDS
@pytest.mark.parametrize("tower_type", [RAPID, CANNON])
def test_an_instant_hit_is_dealt_before_any_save(new_game, speed, tower_type):
    """Flashes aren't saved, and none can owe damage between two ticks."""
    game = started(new_game, speed)
    tower(game, tower_type, build_cells(game, 8)[7], level=1)
    target = enemy(game, 1)
    flashes = 0
    for _ in range(200):
        tick(game)
        for shot in game.shots():
            if isinstance(shot, MuzzleFlash):
                flashes += 1
                assert shot._damage_dealt
    assert flashes
    assert target.hp < 10**6
    game._save_game()
    assert "shots" not in saved(game)


# ── loading ──────────────────────────────────────────────────────────────────


def mixed_save(new_game) -> Game:
    """A saved run with one live missile (first), one bomb and one shell."""
    game = started(new_game)
    cells = build_cells(game, 8)
    tower(game, MISSILE, cells[3])
    target = tower(game, RAPID, cells[7], loaded=False)
    plane(game)
    enemy(game, 1)
    tank_fires(game, target)
    game._save_game()
    assert [s["kind"] for s in saved(game)["shots"]] == ["missile", "bomb", "shell"]
    return game


def load_edited(new_game, game, edit) -> Game:
    data = saved(game)
    edit(data)
    game.save_store.path.write_text(json.dumps(data), encoding="utf-8")
    loaded = new_game()
    loaded._load_game()
    return loaded


def set_shot(index, **values):
    return lambda data: data["shots"][index].update(values)


def drop_key(index, key):
    return lambda data: data["shots"][index].pop(key)


MISSILE_AT, BOMB_AT, SHELL_AT = 0, 1, 2
BROKEN = {
    "not a dict": (lambda d: d["shots"].__setitem__(0, 5), MISSILE_AT),
    "empty": (lambda d: d["shots"].__setitem__(0, {}), MISSILE_AT),
    "unknown kind": (set_shot(0, kind="laser"), MISSILE_AT),
    "unhashable kind": (set_shot(0, kind=[]), MISSILE_AT),
    "no tower": (set_shot(0, tower=99), MISSILE_AT),
    "negative tower": (set_shot(0, tower=-3), MISSILE_AT),
    "text tower": (set_shot(0, tower="0"), MISSILE_AT),
    "wrong tower type": (set_shot(0, tower=1), MISSILE_AT),
    "no enemy": (set_shot(0, target=404), MISSILE_AT),
    "no level": (set_shot(0, level=9), MISSILE_AT),
    "text level": (set_shot(0, level="1"), MISSILE_AT),
    "no position": (drop_key(0, "position"), MISSILE_AT),
    "short position": (set_shot(0, position=[1]), MISSILE_AT),
    "nan position": (set_shot(0, position=[float("nan"), 0]), MISSILE_AT),
    "huge position": (set_shot(0, position=[1e300, 0]), MISSILE_AT),
    "vast number": (set_shot(0, position=[10**400, 0]), MISSILE_AT),
    "text damage": (set_shot(0, damage="12"), MISSILE_AT),
    "negative damage": (set_shot(0, damage=-5), MISSILE_AT),
    "text angle": (set_shot(0, angle=None), MISSILE_AT),
    "endless velocity": (set_shot(1, velocity=[float("inf"), 0]), BOMB_AT),
    "negative radius": (set_shot(1, radius=-1), BOMB_AT),
    "negative age": (set_shot(1, age_ms=-1), BOMB_AT),
    "bomb from a gun": (set_shot(1, tower=0), BOMB_AT),
    "shell at a plane": (set_shot(2, target=2), SHELL_AT),
    "shell at nothing": (set_shot(2, target=None), SHELL_AT),
    "shell from nobody": (set_shot(2, tank=404), SHELL_AT),
    "shell from a soldier": (set_shot(2, tank=1), SHELL_AT),
}


@pytest.mark.parametrize("name", BROKEN)
def test_a_broken_shot_is_skipped_and_the_run_loads(new_game, caplog, name):
    edit, broken = BROKEN[name]
    game = mixed_save(new_game)
    with caplog.at_level(logging.WARNING):
        loaded = load_edited(new_game, game, edit)
    assert "Skipped a saved shot" in caplog.text
    assert len(loaded.towers) == 3 and len(loaded.enemies) == 2
    kinds = [type(s) for s in flying(loaded)]
    assert sorted(kinds, key=str) == sorted(
        (k for i, k in enumerate([Projectile, Bomb, TankBullet]) if i != broken),
        key=str,
    )
    for _ in range(200):
        loaded._tick()  # the rest plays on


@pytest.mark.parametrize("value", [{}, "shots", 7])
def test_a_broken_shot_list_is_skipped(new_game, caplog, value):
    game = mixed_save(new_game)
    with caplog.at_level(logging.WARNING):
        loaded = load_edited(new_game, game, lambda d: d.update(shots=value))
    assert "Skipped the saved shots" in caplog.text
    assert len(loaded.towers) == 3 and not flying(loaded)


def blocked_cell(game) -> tuple[int, int]:
    grid = game.tilemap.buildable_grid
    return next(
        (r, c) for r, line in enumerate(grid) for c, ok in enumerate(line) if not ok
    )


def test_a_removed_towers_shots_and_shells_at_it_are_dropped(new_game, caplog):
    game = mixed_save(new_game)
    row, col = blocked_cell(game)

    def block(data):
        data["towers"][0].update(row=row, col=col)  # the missile's
        data["towers"][1].update(row=row, col=col)  # the shell's target

    with caplog.at_level(logging.WARNING):
        loaded = load_edited(new_game, game, block)
    assert [type(s) for s in flying(loaded)] == [Bomb]
    assert len(loaded.towers) == 1
    assert caplog.text.count("Skipped a saved shot") == 2


def test_an_orphan_outlives_the_removal_of_the_tower_before_it(new_game):
    game = started(new_game)
    cell = build_cells(game, 4)[3]
    towers = [tower(game, MISSILE, cell, loaded=i == 2) for i in range(3)]
    enemy(game, 1)
    tick(game)
    game.towers.remove(towers[2])
    game._tower_sold(towers[2], 2)
    game._save_game()
    assert saved(game)["shots"][0]["after"] == 1
    row, col = blocked_cell(game)
    loaded = load_edited(
        new_game, game, lambda d: d["towers"][1].update(row=row, col=col)
    )
    (orphan,) = loaded.orphan_tower_shots
    assert orphan.after is loaded.towers[0]


def test_loading_makes_no_sound_or_effect(new_game, monkeypatch):
    mixed_save(new_game)
    loaded = new_game()
    played: list = []
    monkeypatch.setattr(loaded.audio, "play_sfx", played.append)
    loaded._load_game()
    assert flying(loaded)
    assert not played
    assert not loaded.hit_feedback._hits
    assert not loaded.bomb_impacts.explosions
    assert not loaded.death_feedback.enemy_blasts


def test_a_new_game_and_another_run_leave_no_shots(new_game):
    game = mixed_save(new_game)
    game._load_game()
    game._load_game()  # loading again doesn't double them
    assert len(flying(game)) == 3
    game._start_new_game()
    assert not flying(game) and not game.orphan_shots
    game._save_game()
    assert "shots" not in saved(game)

    tank_game = mixed_save(new_game)
    other = saved(tank_game)
    del other["shots"]
    game._load_game()
    assert len(flying(game)) == 3
    game.save_store.path.write_text(json.dumps(other), encoding="utf-8")
    game._load_game()
    assert not flying(game) and not game.orphan_shots


def test_the_other_parts_of_the_save_are_as_without_shots(new_game):
    game = mixed_save(new_game)
    with_shots = saved(game)
    for t in game.towers:
        t.bullets.clear()
    for e in game.enemies:
        getattr(e, "bullets", []).clear()
    game._save_game()
    without = saved(game)
    assert list(with_shots) == [*without, "shots"]
    del with_shots["shots"]
    assert json.dumps(with_shots) == json.dumps(without)


# ── reload timers after a load ───────────────────────────────────────────────
# Reload times aren't saved: every shooter starts a full one at the load. These
# tests let the loaded run fire on.


@pytest.fixture
def standing(monkeypatch):
    """Enemies stand still, so they stay in range however long a reload takes."""
    monkeypatch.setattr(Enemy, "move", lambda self, game_speed: None)


def armed_run(new_game, clock=12345.678) -> Game:
    """A missile tower, a tank and a plane, each about to fire, one tick in."""
    game = started(new_game, clock=clock)
    cells = build_cells(game, 8)
    tower(game, MISSILE, cells[3])
    target = tower(game, RAPID, cells[7], loaded=False)
    target.hp = 10**6  # outlasts every shell
    plane(game)
    enemy(game, 1)
    enemy(game, 9, TANK)._last_fire_time = -NEVER
    tick(game)
    assert {type(s) for s in flying(game)} == {Projectile, Bomb, TankBullet}
    return game


def fire(game, ticks) -> dict[type, list[int]]:
    """Ticks `game` and returns, per kind of shot, the ticks (1 is the first)
    on which a new one was fired."""
    seen = flying(game)  # kept, so no new shot can take an old one's id
    fired: dict[type, list[int]] = {Projectile: [], Bomb: [], TankBullet: []}
    for number in range(1, ticks + 1):
        game._tick()
        for shot in flying(game):
            if all(shot is not old for old in seen):
                seen.append(shot)
                fired[type(shot)].append(number)
    return fired


def reload_times(game) -> dict[type, float]:
    missile = next(t for t in game.towers if t.tower_type == MISSILE)
    tank = next(e for e in game.enemies if e.enemy_type == TANK)
    plane_tower = next(t for t in game.towers if t.is_flying)
    return {
        Projectile: missile.speed,
        TankBullet: tank.fire_interval_ms,
        Bomb: plane_tower.bomb_interval_ms,
    }


def test_leaving_and_continuing_gives_no_extra_shots(new_game, standing):
    """Main menu > Continue again and again, in one session."""
    rounds, ticks = 30, 10
    uninterrupted = fire(armed_run(new_game), rounds * ticks)
    game = armed_run(new_game)
    total: dict[type, int] = dict.fromkeys(uninterrupted, 0)
    for _ in range(rounds):
        game._save_game()
        game._load_game()
        for kind, when in fire(game, ticks).items():
            total[kind] += len(when)
    for kind, when in uninterrupted.items():
        assert total[kind] <= len(when), kind.__name__


@pytest.mark.parametrize("fresh", [False, True])
def test_every_shooter_waits_a_full_reload_after_a_load(new_game, standing, fresh):
    game = armed_run(new_game)
    game._save_game()
    if fresh:
        game = new_game()
    game._load_game()
    reloads = reload_times(game)  # the plane leaves the map while firing
    fired = fire(game, 500)
    for kind, reload_ms in reloads.items():
        waited = fired[kind][0] * TICK_MS
        # A plane's timer starts on its first tick; float sums of game time
        # can move a shot by a tick either way.
        assert reload_ms - TICK_MS / 2 <= waited <= reload_ms + 2.5 * TICK_MS, kind


def test_a_fresh_process_and_the_same_session_load_alike(new_game, standing):
    game = armed_run(new_game)
    game._save_game()
    fresh = new_game()
    fresh._load_game()
    game._load_game()
    assert (fresh.game_state.time_ms, game.game_state.time_ms > 0) == (0, True)
    mine, theirs = fire(game, 500), fire(fresh, 500)
    for kind, when in theirs.items():
        assert when and abs(mine[kind][0] - when[0]) <= 1, kind.__name__


def test_a_built_or_repaired_tower_is_still_ready_at_once(new_game, standing):
    game = armed_run(new_game)
    game._save_game()
    game._load_game()
    missile = game.towers[0]
    missile.decrease_hp(missile.hp, game)
    missile.repair()
    take_aim(game)  # it faces right again
    assert fire(game, 1)[Projectile] == [1]
