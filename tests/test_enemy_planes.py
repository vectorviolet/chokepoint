"""Enemy planes (#19): when they come, how they fly, which towers hit them and
how hard, how they are drawn, picked and saved, and the arrows that announce them."""

import json
import random

import pygame
import pytest
from pygame.math import Vector2

import gameplay.combat.targeting as targeting
from app.game import Game
from domain.game_state import CANNON_TYPE, GUN_TYPE, MISSILE_TYPE, PLANE_TYPE
from gameplay.combat.enemy_factory import create_enemy, route_of
from gameplay.combat.enemy_plane import EnemyPlane
from gameplay.combat.projectile import Bomb
from gameplay.combat.wave_manager import PLANE_WAVES, WAVE_COMPOSITIONS, WaveManager
from gameplay.flight_line import line_rng
from gameplay.menu_demo import MenuDemo
from gameplay.towers import TowerFactory
from gameplay.towers.ground_tower import AIM_AHEAD_PX
from ui.debug_borders import draw_world_borders, entity_box, extra_boxes, label_for
from ui.path_arrows import FLIGHT_COLOR
from util.config_loader import (
    load_air_strike_config,
    load_enemy_stats,
    load_plane_waves,
    load_tower_config,
    parse_air_share,
    parse_plane_waves,
)
from util.constants import TICK_MS

AIR = 7
GRUNT, HEAVY = 1, 4
SPOT = Vector2(800, 800)  # away from the map's edges


@pytest.fixture
def game(monkeypatch, fake_ticks) -> Game:
    """A run without a wave of its own: only what a test puts in it."""
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    g = Game()
    g.flight_rng = line_rng(70)  # level, in from the left
    g._start_new_game()
    g.wave_manager._current_level = 1  # its queue stays empty
    g.game_state.is_started = True
    g.game_state.time_ms = 50_000.0
    return g


def add_enemy(game, enemy_type, at, hp=None):
    route = route_of(enemy_type, game.tilemap.waypoints, game.game_state)
    enemy = create_enemy(len(game.enemies) + 1, enemy_type, 1, route, game.assets)
    enemy.position = Vector2(at)
    enemy.rect.center = enemy.position
    enemy.mov_speed = 0
    if hp is not None:
        enemy.hp = enemy.max_hp = hp
    game.enemies.append(enemy)
    return enemy


def add_tower(game, tower_type, at=SPOT, level=1):
    tower = TowerFactory.create(
        tower_type,
        int(at[1] // 64),
        int(at[0] // 64),
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
        level=level,
    )
    game.towers.append(tower)
    return tower


def ticks(game, count):
    for _ in range(count):
        game._tick()


# ── outside the map ──────────────────────────────────────────────────────────

EDGE_ROW = 1364  # the fixture's line: in over the left edge, out over the right


def fly_over(game, x) -> EnemyPlane:
    """A plane on the run's line that is at `x` now and really flies."""
    plane = add_enemy(game, AIR, (x, EDGE_ROW), hp=10_000)
    plane.mov_speed = 1.2
    return plane


def over(game, plane) -> bool:
    return 0 <= plane.position.x <= game.tilemap.map_width


@pytest.mark.parametrize("tower_type", [GUN_TYPE, MISSILE_TYPE])
def test_a_tower_at_the_edge_waits_until_the_plane_is_over_the_map(game, tower_type):
    plane = fly_over(game, -60)
    tower = add_tower(game, tower_type, (96, EDGE_ROW))
    while not over(game, plane):
        ticks(game, 1)
        assert tower.last_reload_time == 0 and not tower.bullets
        assert tower._settled_on is None and tower.aim_angle is None
    ticks(game, 165 * 2)
    assert plane.hp < plane.max_hp


@pytest.mark.parametrize("tower_type", [GUN_TYPE, MISSILE_TYPE])
def test_a_tower_drops_a_plane_that_leaves_the_map(game, tower_type):
    edge = game.tilemap.map_width
    plane = fly_over(game, edge - 60)
    tower = add_tower(game, tower_type, (edge - 96, EDGE_ROW))
    while over(game, plane):
        # Ready at any moment, so the one it settled on is the one it fires at.
        tower.last_reload_time = 0
        ticks(game, 1)
    assert plane.hp < plane.max_hp
    tower.last_reload_time = 0
    tower._settled_on = plane
    fired = []
    tower._shoot = fired.append
    ticks(game, 20)
    assert plane in game.enemies and not over(game, plane)
    assert not fired and tower._settled_on is None


def test_a_plane_off_the_map_hides_no_enemy_behind_it(game):
    add_enemy(game, AIR, (-10, EDGE_ROW))
    grunt = add_enemy(game, GRUNT, (140, EDGE_ROW), hp=1000)
    gun = add_tower(game, GUN_TYPE, (32, EDGE_ROW))
    launcher = add_tower(game, MISSILE_TYPE, (32, EDGE_ROW + 64))
    fired = []
    launcher._shoot = fired.append
    ticks(game, 165)
    assert grunt.hp < grunt.max_hp and gun.last_reload_time
    assert fired and set(fired) == {grunt}


@pytest.mark.parametrize(
    "at,in_play",
    [((0, 500), True), ((-1, 500), False), ((500, -1), False), ((500, 0), True)],
)
def test_a_plane_off_the_map_cant_be_picked_and_shows_nothing(
    game, monkeypatch, at, in_play
):
    game.panel_manager.current_panel = "game"
    plane = add_enemy(game, AIR, at)
    plane.hp -= 1
    game.camera.scale = game.size[1] / game.tilemap.map_height  # room around the map
    game.camera.center_on((1504, 1088))
    monkeypatch.setattr(game.tower_controller, "is_over_ui", lambda pos: False)
    monkeypatch.setattr(
        game.camera, "screen_to_world", lambda pos: Vector2(plane.position)
    )
    mouse = (900, 500)
    found = plane if in_play else None
    assert game.tower_controller.get_clicked_enemy(mouse) is found
    assert (game.tower_controller.object_at(mouse) is plane) == in_play

    game.game_state.selected_enemy = plane
    labels = []
    monkeypatch.setattr(
        game.enemy_hp_label, "draw", lambda surface, camera, enemy: labels.append(enemy)
    )
    game._draw_game()
    assert labels == [found]

    def borders() -> bytes:  # F2's
        surface = pygame.Surface(game.size)
        draw_world_borders(surface, game.camera, game, game.game_area, None, None)
        return pygame.image.tobytes(surface, "RGB")

    with_plane = borders()
    game.enemies.remove(plane)
    assert (with_plane != borders()) == in_play
    game.enemies.append(plane)

    ticks(game, 1)  # still selected until it is gone
    assert game.game_state.selected_enemy is plane


# ── the waves ────────────────────────────────────────────────────────────────


def queue_of(level, waypoints=None):
    manager = WaveManager(waypoints or [Vector2(), Vector2(10, 0)], None)
    manager._build_queue(level)
    return manager._spawn_queue


@pytest.mark.parametrize(
    "wave,planes",
    [(1, 0), (15, 0), (16, 2), (17, 2), (18, 3), (25, 6), (30, 9), (31, 9), (40, 14)],
)
def test_two_planes_in_wave_16_and_one_more_every_second_wave(wave, planes):
    assert queue_of(wave).count(AIR) == planes


@pytest.mark.parametrize("wave", [16, 19, 25, 36])
def test_they_are_spread_evenly_over_the_second_half_of_the_wave(wave):
    queue = queue_of(wave)
    walking = [t for t in queue if t != AIR]
    before = [sum(t != AIR for t in queue[:i]) for i, t in enumerate(queue) if t == AIR]
    half = len(walking) // 2
    gaps = [b - a for a, b in zip([half, *before], [*before, len(walking)])]

    assert min(gaps) > 0  # none before the middle, none last
    assert max(gaps) - min(gaps) <= 1
    if wave in WAVE_COMPOSITIONS:  # the rest of the wave stays as it was
        groups = WAVE_COMPOSITIONS[wave].groups
        assert walking == [t for t, count in groups for _ in range(count)]


def test_the_numbers_are_the_owners():
    stats = load_enemy_stats()[AIR]
    assert (stats.hp, stats.speed, stats.kill_money, stats.damage) == (70, 1.2, 12, 1)
    assert stats.flies
    planes = load_plane_waves()
    assert (planes.first_wave, planes.count, planes.one_more_every) == (16, 2, 2)
    assert (planes.after, planes.min_line) == (0.5, 2000)


@pytest.mark.parametrize(
    "change",
    [
        {"type": 1},
        {"type": 99},
        {"first_wave": 1},
        {"count": 0},
        {"one_more_every": 0},
        {"count": 1.5},
        {"after": 1.5},
        {"after": None},
        {"min_line": 0},
        {"min_line": "long"},
        {"min_line": float("inf")},
    ],
)
def test_a_bad_planes_entry_is_refused(change):
    good = dict(
        type=AIR, first_wave=16, count=2, one_more_every=2, after=0.5, min_line=2000
    )
    parse_plane_waves(good, load_enemy_stats())
    with pytest.raises(ValueError):
        parse_plane_waves({**good, **change}, load_enemy_stats())


def test_the_menu_demo_has_none(assets, tower_config, game):
    demo = MenuDemo(game.tilemap, assets, tower_config, (640, 360), random.Random(1))
    manager = demo.wave_manager
    for wave in range(8, 30):
        manager._build_queue(wave)
        assert manager._spawn_queue
        assert AIR not in manager._spawn_queue


# ── the flight ───────────────────────────────────────────────────────────────


def test_it_flies_the_runs_line_and_costs_one_life(game):
    line = game.game_state.flight_line
    start, end = line.points
    game.wave_manager._spawn_queue = [AIR]
    ticks(game, 1)
    (plane,) = game.enemies
    assert isinstance(plane, EnemyPlane)
    lives = game.game_state.lives

    flown = 0
    while game.enemies:
        off = abs((plane.position - start).cross((end - start).normalize()))
        assert off < 0.01
        assert game.game_state.lives == lives  # not before it has crossed
        ticks(game, 1)
        flown += 1
        assert flown < 4000

    way = line.route[0].distance_to(line.route[1])
    assert flown == pytest.approx(way / 1.2, abs=3)
    assert game.game_state.lives == lives - 1
    assert not hasattr(plane, "bullets")  # it has no gun


def test_every_plane_of_a_run_flies_the_same_line(game):
    line = game.game_state.flight_line
    manager = game.wave_manager
    for wave in (16, 17, 30):
        game.game_state.level = manager._current_level = wave
        manager._spawn_queue, manager._queue_index = [AIR, GRUNT, AIR], 0
        for _ in range(3):
            game.game_state.time_ms += 2000
            manager.update(game.enemies, game.game_state)
    planes = [e for e in game.enemies if e.is_flying]
    assert len(planes) == 6
    assert all(p.waypoints == line.route for p in planes)
    walking = [e for e in game.enemies if not e.is_flying]
    assert all(e.waypoints is game.tilemap.waypoints for e in walking)


# ── who hits them ────────────────────────────────────────────────────────────


def test_the_shares_are_in_the_towers_config():
    config = load_tower_config()
    shares = [config.air_share(t) for t in (GUN_TYPE, MISSILE_TYPE, CANNON_TYPE)]
    assert shares == [0.5, 1, 0]
    assert config.air_share(PLANE_TYPE) == 0


@pytest.mark.parametrize("share", [None, True, -0.1, 1.1, "half", float("nan")])
def test_a_bad_air_share_is_refused(share):
    with pytest.raises(ValueError, match="tower 3"):
        parse_air_share({"type": 3, "air_share": share})


@pytest.mark.parametrize(
    "tower_type,damage,taken",
    [
        (GUN_TYPE, 12, 6),
        (GUN_TYPE, 13, 6),
        (GUN_TYPE, 1, 1),
        (MISSILE_TYPE, 40, 40),
        (CANNON_TYPE, 90, 0),
        (PLANE_TYPE, 200, 0),
    ],
)
def test_a_plane_takes_each_towers_share(game, tower_type, damage, taken):
    plane = add_enemy(game, AIR, SPOT, hp=1000)
    tower = add_tower(game, tower_type)

    plane.decrease_hp(damage, game, tower)

    assert plane.hp == 1000 - taken
    assert tower.damage_dealt == taken
    assert game.hit_feedback.is_flashing(plane) is (taken > 0)


@pytest.mark.parametrize("tower_type,taken", [(GUN_TYPE, 6), (MISSILE_TYPE, 40)])
def test_guns_and_launchers_shoot_planes_down(game, tower_type, taken):
    plane = add_enemy(game, AIR, SPOT + (100, 0), hp=taken)
    tower = add_tower(game, tower_type)
    money = game.game_state.money

    ticks(game, 400)

    assert game.enemies == []
    assert tower.kills == 1
    assert game.game_state.money == money + plane.kill_money


def test_a_bomb_hits_the_enemies_under_a_plane_but_not_the_plane(game):
    plane = add_enemy(game, AIR, SPOT)
    grunt = add_enemy(game, HEAVY, SPOT, hp=1000)
    bomb = Bomb(add_tower(game, PLANE_TYPE), Vector2())
    bomb.position = Vector2(SPOT)

    bomb._detonate(game)

    assert plane.hp == plane.max_hp
    assert grunt.hp == 1000 - bomb.damage


# ── cannons ──────────────────────────────────────────────────────────────────


def test_a_cannon_does_not_even_turn_to_a_plane(game):
    cannon = add_tower(game, CANNON_TYPE)
    add_enemy(game, AIR, cannon.position + (0, 150))
    add_enemy(game, AIR, cannon.position + (0, cannon.range + AIM_AHEAD_PX / 2))

    ticks(game, 600)

    assert cannon.aim_angle is None
    assert cannon.barrel_angle == 0
    assert not cannon.bullets


def test_a_cannon_shoots_the_enemy_behind_a_nearer_plane(game):
    cannon = add_tower(game, CANNON_TYPE)
    plane = add_enemy(game, AIR, cannon.position + (0, 120))
    heavy = add_enemy(game, HEAVY, cannon.position + (200, 0), hp=10_000)

    ticks(game, 800)

    assert cannon.aim_angle == 0
    assert heavy.hp < 10_000
    assert plane.hp == plane.max_hp


def test_a_cannon_follows_the_enemy_about_to_arrive_not_the_plane(game):
    cannon = add_tower(game, CANNON_TYPE)
    add_enemy(game, AIR, cannon.position + (0, 120))
    add_enemy(game, HEAVY, cannon.position + (cannon.range + AIM_AHEAD_PX / 2, 0))

    ticks(game, 200)

    assert cannon.aim_angle == 0
    assert not cannon.bullets


def test_a_cannon_keeps_the_enemy_it_settled_on_as_a_plane_passes(game):
    cannon = add_tower(game, CANNON_TYPE)
    heavy = add_enemy(game, HEAVY, cannon.position + (200, 0), hp=10_000)
    ticks(game, 1)
    assert cannon._settled_on is heavy or heavy.hp < 10_000
    add_enemy(game, AIR, cannon.position + (0, 120))

    ticks(game, 5)

    assert cannon._settled_on in (heavy, None)
    assert cannon.aim_angle == 0


def test_the_cannons_share_one_grid_of_the_ground_enemies(game, monkeypatch):
    made = []

    class Counted(targeting.EnemyGrid):
        def __init__(self, *args):
            made.append(len(args[0]))
            super().__init__(*args)

    monkeypatch.setattr(targeting, "EnemyGrid", Counted)
    monkeypatch.setattr("gameplay.battle.EnemyGrid", Counted)
    for i in range(12):
        add_tower(game, CANNON_TYPE, SPOT + (64 * i, 0))
    add_enemy(game, HEAVY, SPOT + (0, 200), hp=10**6)

    ticks(game, 1)
    assert made == [1]  # no planes: nothing extra

    made.clear()
    add_enemy(game, AIR, SPOT + (0, 100))
    ticks(game, 1)
    assert made == [2, 1]


def test_the_ground_grid_follows_kills(game):
    plane = add_enemy(game, AIR, SPOT)
    first = add_enemy(game, HEAVY, SPOT + (10, 0))
    second = add_enemy(game, HEAVY, SPOT + (20, 0))
    grid = targeting.EnemyGrid(game.enemies)
    assert grid.ground.nearest_in_range(SPOT, 100)[0] is first

    kept = grid.ground
    game.enemies.remove(plane)
    assert grid.ground is kept
    game.enemies.remove(first)
    assert grid.ground.nearest_in_range(SPOT, 100)[0] is second


# ── drawing and picking ──────────────────────────────────────────────────────


def recorded(game, monkeypatch) -> list:
    drawn: list = []
    real = game.camera.draw
    monkeypatch.setattr(
        game.camera, "draw", lambda s, o, *a: drawn.append(o) or real(s, o, *a)
    )
    shadow = EnemyPlane.draw_shadow
    monkeypatch.setattr(
        EnemyPlane,
        "draw_shadow",
        lambda self, *a: drawn.append(("shadow", self)) or shadow(self, *a),
    )
    for owner, name in (
        (game.death_feedback, "draw_blasts"),
        (game.flight_arrows, "draw"),
        (game.hit_feedback, "draw_air_sparks"),
    ):
        real_draw = getattr(owner, name)
        monkeypatch.setattr(
            owner, name, lambda *a, n=name, f=real_draw: drawn.append(n) or f(*a)
        )
    game.camera.center_on(SPOT)
    game._draw_battle(pygame.Surface(game.size), game.camera)
    return drawn


def test_planes_are_drawn_over_the_battle_and_under_the_air_strike(game, monkeypatch):
    plane = add_enemy(game, AIR, SPOT)
    grunt = add_enemy(game, GRUNT, SPOT)  # later in the list, still under it
    other = add_enemy(game, AIR, SPOT + (30, 0))
    ours = add_tower(game, PLANE_TYPE)
    ours.place(SPOT)

    drawn = recorded(game, monkeypatch)

    order = [
        grunt,
        "draw_blasts",
        "draw",  # the arrows
        ("shadow", plane),
        ("shadow", other),
        plane,
        other,
        "draw_air_sparks",
        ours,
    ]
    assert [x for x in drawn if x in order] == order


def test_ours_and_an_enemy_plane_on_one_spot_both_show(game):
    """Each changes the picture that the other one leaves."""
    plane = add_enemy(game, AIR, SPOT)
    ours = add_tower(game, PLANE_TYPE)
    ours.place(SPOT)
    game.camera.center_on(SPOT)

    def picture(enemies, towers):
        game.enemies[:], game.towers[:] = enemies, towers
        surface = pygame.Surface(game.size)
        game._draw_battle(surface, game.camera)
        return pygame.surfarray.array3d(surface)

    both = picture([plane], [ours])
    assert (both != picture([], [ours])).any(axis=2).sum() > 300
    assert (both != picture([plane], [])).any(axis=2).sum() > 300


def test_a_hit_on_a_plane_sparks_over_it(game):
    plane = add_enemy(game, AIR, SPOT)
    grunt = add_enemy(game, GRUNT, SPOT + (200, 0))
    game.camera.center_on(SPOT)

    def sparks(draw):
        surface = pygame.Surface(game.size, pygame.SRCALPHA)
        draw(surface, game.camera)
        return surface.get_bounding_rect().size != (0, 0)

    game.hit_feedback.target_hit(plane, SPOT + (50, 0))
    game.hit_feedback.update(20)
    assert sparks(game.hit_feedback.draw_air_sparks)
    assert not sparks(game.hit_feedback.draw_sparks)
    game.hit_feedback.clear()
    game.hit_feedback.target_hit(grunt, SPOT)
    game.hit_feedback.update(20)
    assert sparks(game.hit_feedback.draw_sparks)
    assert not sparks(game.hit_feedback.draw_air_sparks)


def test_a_click_picks_the_plane_over_a_walking_enemy(game):
    plane = add_enemy(game, AIR, SPOT)
    grunt = add_enemy(game, GRUNT, SPOT)
    game.camera.center_on(SPOT)
    at = tuple(game.camera.world_to_screen(SPOT))

    assert game.tower_controller.object_at(at) is plane
    game.enemies.remove(plane)
    assert game.tower_controller.object_at(at) is grunt


def test_f2_outlines_the_plane_and_its_shadow_where_they_are_drawn(game):
    plane = add_enemy(game, AIR, SPOT)
    game.camera.center_on(SPOT)
    boxes = [entity_box(game.camera, plane), *extra_boxes(game.camera, plane)]
    draws = (
        lambda s: game.camera.draw(s, plane),
        lambda s: plane.draw_shadow(s, game.camera),
    )
    images = (plane.image, plane.shadow_image)
    assert len(boxes) == 2
    for box, draw, image in zip(boxes, draws, images):
        surface = pygame.Surface(game.size, pygame.SRCALPHA)
        draw(surface)
        seen = image.get_bounding_rect().move(box.topleft)
        assert surface.get_bounding_rect() == seen
    assert label_for(plane) == "Enemy plane HP 70/70"


def test_a_killed_plane_explodes(game):
    plane = add_enemy(game, AIR, SPOT, hp=1)
    plane.decrease_hp(5, game)
    surface = pygame.Surface(game.size, pygame.SRCALPHA)
    game.camera.center_on(SPOT)
    game.death_feedback.update(50)
    game.death_feedback.draw_blasts(surface, game.camera)
    assert surface.get_bounding_rect().collidepoint(
        game.camera.world_to_screen(SPOT)  # the blast is where it was hit
    )


def test_the_air_strike_never_flies_the_enemys_gray_plane(assets):
    config = load_air_strike_config()
    gray = assets.image_path(f"enemy_{AIR}")
    ours = {assets.image_path(f"tower_4_lvl{n}") for n in config.sprites}
    assert len(ours) == 1 and gray not in ours
    assert config.scales == sorted(set(config.scales))  # still growing


# ── saves ────────────────────────────────────────────────────────────────────


def test_a_plane_saved_mid_flight_flies_on_the_same(game):
    game.wave_manager._current_level = 1
    game.wave_manager._spawn_queue = [AIR]
    ticks(game, 701)
    game.enemies[0].hp = 33
    game._save_game()
    loaded = Game()
    loaded.save_store = game.save_store
    loaded._load_game()

    (a,), (b,) = game.enemies, loaded.enemies
    assert type(b) is EnemyPlane
    for one, other in ((a.image, b.image), (a.shadow_image, b.shadow_image)):
        assert pygame.image.tobytes(one, "RGBA") == pygame.image.tobytes(other, "RGBA")
    lives = game.game_state.lives
    while game.enemies:
        assert (a.position, a.hp, a.rect) == (b.position, b.hp, b.rect)
        ticks(game, 1)
        ticks(loaded, 1)
    assert not loaded.enemies
    assert game.game_state.lives == loaded.game_state.lives == lives - 1


def test_a_plane_adds_no_keys_to_the_save(game):
    grunt = add_enemy(game, GRUNT, SPOT).to_save()
    plane = add_enemy(game, AIR, SPOT).to_save()
    assert list(plane) == list(grunt)
    assert json.loads(json.dumps(plane)) == plane


# ── the route, shown ahead ───────────────────────────────────────────────────


def in_wave(game, wave, spawned=1, queue=None):
    game.game_state.level = wave
    manager = game.wave_manager
    manager._current_level = wave
    manager._build_queue(wave)
    if queue is not None:
        manager._spawn_queue = queue
    manager._queue_index = spawned
    return manager


def arrows_drawn(game) -> bool:
    surface = pygame.Surface(game.size, pygame.SRCALPHA)
    start, end = game.game_state.flight_line.points
    game.camera.center_on(start.move_towards(end, 300))
    game.flight_arrows.clock_ms = 500
    game.flight_arrows.draw(surface, game.camera)
    seen = surface.get_bounding_rect().size != (0, 0)
    if seen:
        reds = pygame.mask.from_threshold(surface, FLIGHT_COLOR, (30, 30, 30, 40))
        assert reds.count() > 50
    return seen


def test_the_arrows_show_from_the_wave_before_until_the_first_plane(game):
    first = PLANE_WAVES.first_wave
    in_wave(game, first - 2, 0)
    assert not arrows_drawn(game)
    manager = in_wave(game, first - 1, 0)
    assert arrows_drawn(game)
    manager._queue_index = manager.wave_size  # through to its end
    assert arrows_drawn(game)
    manager = in_wave(game, first, 0)
    at = manager._spawn_queue.index(AIR)
    manager._queue_index = at
    assert arrows_drawn(game)
    manager._queue_index = at + 1
    assert not arrows_drawn(game)
    manager._queue_index = manager.wave_size
    assert not arrows_drawn(game)
    in_wave(game, first + 1, 0)
    assert not arrows_drawn(game)


def test_a_new_run_has_no_arrows(game):
    in_wave(game, 15)
    game._start_new_game()
    assert not arrows_drawn(game)


@pytest.mark.parametrize("wave,shown", [(14, False), (15, True), (16, True)])
def test_a_loaded_run_shows_them_too(game, wave, shown):
    in_wave(game, wave)
    game._save_game()
    loaded = Game()
    loaded.save_store = game.save_store
    loaded._load_game()
    assert arrows_drawn(loaded) is shown


def test_an_older_saves_later_wave_without_planes_shows_the_next_ones(game):
    in_wave(game, 20, queue=[GRUNT, HEAVY])
    assert arrows_drawn(game)
    in_wave(game, 21)
    assert not arrows_drawn(game)


def test_the_arrows_fly_the_planes_line_and_heed_reduce_flashing(game):
    assert [r.points for r in game.flight_arrows.routes] == [
        game.game_state.flight_line.points
    ]
    game.set_reduce_flashing(False)
    assert game.flight_arrows.pulses()
    game.set_reduce_flashing(True)
    assert not game.flight_arrows.pulses()


def test_the_arrows_move_only_while_they_show(game):
    in_wave(game, 15)
    game.flight_arrows.reset()
    game.flight_arrows.update(100)
    assert game.flight_arrows.clock_ms == 100
    in_wave(game, 17)
    game.flight_arrows.update(TICK_MS)
    assert game.flight_arrows.clock_ms == 100
