"""The smoke of cannons and missiles (ui.shot_smoke, #305): where it shows, how
it fades, its caps, when it is cleared, and that it changes nothing else."""

import json
import math
import random
from functools import partial
from types import SimpleNamespace

import pygame
import pytest
from pygame.math import Vector2

import app.game
from app.game import Game
from gameplay.combat.enemy import Enemy
from gameplay.combat.projectile import MuzzleFlash, Projectile
from gameplay.menu_demo import MenuDemo
from gameplay.tilemap import Tilemap
from gameplay.towers import TowerFactory
from pygamine import Camera, SaveStore
from ui import shot_smoke
from ui.shot_smoke import (
    MAX_PUFFS,
    MAX_TRAIL,
    PUFF_FORWARD,
    PUFF_LIFE_MS,
    STEPS,
    TRAIL_CLEARANCE,
    TRAIL_LIFE_MS,
    TRAIL_SPACING,
    ShotSmoke,
)
from util.constants import TICK_MS

RIGHT = Vector2(1, 0)
GROUND = (60, 120, 60)


@pytest.fixture
def smoke():
    return ShotSmoke()


@pytest.fixture
def camera():
    camera = Camera(pygame.Rect(0, 0, 640, 360), 3008, 2176)
    camera.center_on((640, 640))
    return camera


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    game = Game()
    game._start_new_game()
    return game


def drawn(smoke, camera, now_ms) -> pygame.Surface:
    surface = pygame.Surface((640, 360))
    surface.fill(GROUND)
    smoke.draw(surface, camera, now_ms)
    return surface


def changed(surface) -> int:
    """How much lighter than the ground the picture is, all pixels summed."""
    gray = pygame.surfarray.array3d(surface).astype(int)
    assert (gray >= GROUND).all()  # it only lightens: no dark edges
    return int((gray - GROUND).sum())


def missile(x=640.0, angle=0.0, tower_at=(0, 0)):
    return SimpleNamespace(
        position=Vector2(x, 640),
        angle=angle,
        tail_length=26,
        smoked_to=None,
        tower=SimpleNamespace(position=Vector2(tower_at)),
    )


def fly(smoke, shot, step, ticks, now=0.0, tick_ms=TICK_MS):
    for _ in range(ticks):
        shot.position.x += step
        now += tick_ms
        smoke.missile_moved(shot, now)
    return now


# ── the look ─────────────────────────────────────────────────────────────────


def test_a_puff_grows_and_fades_away(smoke, camera):
    smoke.cannon_fired(Vector2(640, 640), RIGHT, 1000)
    at = [PUFF_LIFE_MS * share for share in (0.05, 0.5, 0.95)]
    pictures = [drawn(smoke, camera, 1000 + ms) for ms in at]
    # The light it adds, and the box it covers.
    amounts = [changed(p) for p in pictures]
    ground = pygame.Surface((640, 360))
    ground.fill(GROUND)
    boxes = [pygame.mask.from_threshold(p, GROUND, (1, 1, 1, 255)) for p in pictures]
    widths = []
    for mask in boxes:
        mask.invert()
        rects = mask.get_bounding_rects()
        widths.append(rects[0].unionall(rects[1:]).width)
    assert amounts[0] > amounts[2] > 0
    assert widths[0] < widths[1]
    assert changed(drawn(smoke, camera, 1000 + PUFF_LIFE_MS)) == 0
    assert not smoke.puffs


def test_a_puff_is_just_ahead_of_the_barrel(smoke):
    smoke.cannon_fired(Vector2(640, 640), Vector2(0, 1), 0)
    (piece,) = smoke.puffs
    assert (piece.x, piece.y) == (640, 640 + PUFF_FORWARD)


@pytest.mark.parametrize("zoom", [0.638, 1.0, 2.0])
def test_smoke_is_drawn_at_its_place_at_every_zoom(smoke, camera, zoom):
    camera.scale = zoom
    camera.center_on((640, 640))
    smoke.cannon_fired(Vector2(700, 640), RIGHT, 0)
    surface = drawn(smoke, camera, 100)
    mask = pygame.mask.from_threshold(surface, GROUND, (1, 1, 1, 255))
    mask.invert()
    x, y = mask.centroid()
    center = camera.world_to_screen((700 + PUFF_FORWARD, 640))
    assert (Vector2(x, y) - center).length() < 5 * zoom + 1


def test_smoke_is_the_same_every_time():
    camera = Camera(pygame.Rect(0, 0, 640, 360), 3008, 2176)
    camera.center_on((640, 640))
    state = random.getstate()
    pictures = []
    for _ in range(2):
        smoke = ShotSmoke()
        now = fly(smoke, missile(560), 2, 60)
        smoke.cannon_fired(Vector2(600, 600), RIGHT, now)
        pictures.append(pygame.image.tobytes(drawn(smoke, camera, now + 9), "RGB"))
    assert pictures[0] == pictures[1]
    assert random.getstate() == state


# ── the trail ────────────────────────────────────────────────────────────────


def test_the_trail_stays_where_the_missiles_tail_was(smoke):
    shot = missile(600)
    fly(smoke, shot, 2, 40)
    xs = [piece.x for piece in smoke.trail]
    assert xs[0] == pytest.approx(600 + 2 - 26 + TRAIL_SPACING)
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    assert gaps == pytest.approx([TRAIL_SPACING] * len(gaps))
    tail = shot.position.x - 26
    assert tail - TRAIL_SPACING < xs[-1] <= tail
    before = list(smoke.trail)
    shot.position.y += 300  # it turned away: the smoke doesn't
    smoke.missile_moved(shot, 0)
    assert list(smoke.trail)[: len(before)] == before


@pytest.mark.parametrize("speed", [1, 2, 4])
def test_a_trail_is_as_long_and_dense_at_every_game_speed(smoke, camera, speed):
    now = fly(smoke, missile(300), 2 * speed, 400 // speed, tick_ms=TICK_MS * speed)
    drawn(smoke, camera, now)  # forgets the pieces that have faded
    length = smoke.trail[-1].x - smoke.trail[0].x
    whole = 2 * TRAIL_LIFE_MS / TICK_MS
    assert length == pytest.approx(whole, abs=TRAIL_SPACING + 8)
    assert len(smoke.trail) == pytest.approx(whole / TRAIL_SPACING, abs=2)


def test_the_trail_starts_past_the_launchers_platform(smoke):
    fly(smoke, missile(640, tower_at=(640, 640)), 2, 80)
    assert smoke.trail
    assert min(p.x for p in smoke.trail) >= 640 + TRAIL_CLEARANCE


def test_the_tail_is_measured_to_the_end_of_the_flame(tower_config, assets):
    for level in (1, 2, 3):
        tower = TowerFactory.create(
            2, 5, 5, tower_config, assets, None, map_width=3008, level=level
        )
        shot = Projectile(SimpleNamespace(id=1, position=Vector2(0, 0)), tower)
        solid = shot.image.get_bounding_rect()
        assert shot.tail_length == shot.image.get_width() / 2 - solid.left
        assert 20 < shot.tail_length < 64


# ── the caps ─────────────────────────────────────────────────────────────────


def test_puffs_are_capped_and_none_is_cut_short(smoke, camera):
    for i in range(MAX_PUFFS + 50):
        smoke.cannon_fired(Vector2(i, 0), RIGHT, 0)
    assert len(smoke.puffs) == MAX_PUFFS
    assert smoke.puffs[0].x == PUFF_FORWARD  # the first is still there
    smoke.cannon_fired(Vector2(5, 0), RIGHT, PUFF_LIFE_MS)  # they have faded
    assert len(smoke.puffs) == 1


def test_trails_are_capped_and_the_oldest_piece_goes_first(smoke):
    for i in range(60):
        fly(smoke, missile(1000 * i), 6.5, 20)
    assert len(smoke.trail) == MAX_TRAIL
    assert smoke.trail[-1].x > 58_000
    assert smoke.trail[0].x > 20_000


def test_the_kept_pictures_stay_under_their_bound(smoke, camera):
    sizes = []
    for zoom in (1.0, 2.0):  # the first zoom's are dropped
        camera.scale = zoom
        camera.center_on((640, 640))
        for look in range(8):
            smoke.cannon_fired(Vector2(640, 640), RIGHT, 0)
        fly(smoke, missile(560), 6.5, 10, tick_ms=0)
        for step in range(STEPS):
            drawn(smoke, camera, (step + 0.5) / STEPS * TRAIL_LIFE_MS)
        for step in range(STEPS):
            drawn(smoke, camera, (step + 0.5) / STEPS * PUFF_LIFE_MS)
        kinds = (smoke._puff_looks, smoke._trail_looks)
        images = [i for kind in kinds for i, *_ in kind._images.values()]
        sizes.append(sum(i.get_width() * i.get_height() * 4 for i in images))
        smoke.clear()
    looks = shot_smoke.PUFF_LOOKS + shot_smoke.TRAIL_LOOKS
    assert len(images) == looks * STEPS
    assert sizes[0] < sizes[1] < 1024 * 1024


# ── in the battle ────────────────────────────────────────────────────────────


def put(battle, tower_type, level, tower_config, assets, row=10, col=10):
    tower = TowerFactory.create(
        tower_type, row, col, tower_config, assets, None, map_width=3008, level=level
    )
    battle.towers.append(tower)
    return tower


def tough_enemy(battle, assets, position):
    enemy = Enemy(1, 1, level=1, waypoints=[Vector2(position)] * 2, assets=assets)
    enemy.hp = enemy.max_hp = 10**9
    battle.enemies.append(enemy)
    return enemy


def fire_cannon(battle, tower, enemy):
    tower.now = battle.game_state.time_ms
    for pos, deals in tower._muzzle_positions():
        flash = MuzzleFlash(enemy, tower, pos, deals, tower.barrel_angle)
        tower.bullets.append(flash)
        flash.update(battle)


@pytest.mark.parametrize(
    ("tower_type", "level", "puffs"), [(1, 1, 0), (3, 1, 1), (3, 2, 1)]
)
def test_a_cannon_smokes_once_per_shot_and_a_gun_never(
    game, tower_config, assets, tower_type, level, puffs
):
    tower = put(game, tower_type, level, tower_config, assets)
    enemy = tough_enemy(game, assets, tower.position + Vector2(120, 0))
    fire_cannon(game, tower, enemy)
    for flash in tower.bullets:
        flash.update(game)  # the next tick of the same flash
    assert len(game.shot_smoke.puffs) == puffs
    if puffs:
        x, y = tower.barrel_tip() + tower.barrel_direction() * PUFF_FORWARD
        assert game.shot_smoke.puffs[0][1:3] == (x, y)


def smoky(battle, tower_config, assets):
    tower = put(battle, 3, 2, tower_config, assets)
    enemy = tough_enemy(battle, assets, tower.position + Vector2(200, 0))
    fire_cannon(battle, tower, enemy)
    launcher = put(battle, 2, 3, tower_config, assets, row=12)
    shot = Projectile(enemy, launcher)
    launcher.bullets.append(shot)
    for _ in range(45):
        shot.update(battle)
    assert battle.shot_smoke.puffs
    assert battle.shot_smoke.trail


def test_a_pause_keeps_the_smoke_as_it_is(game, camera, tower_config, assets):
    smoky(game, tower_config, assets)
    game.game_state.is_started = False
    camera.center_on((800, 700))
    pictures = []
    for _ in range(2):
        surface = drawn(game.shot_smoke, camera, game.time_ms)
        pictures.append(pygame.image.tobytes(surface, "RGB"))
        game._update_game(1000)
    assert pictures[0] == pictures[1]
    assert changed(surface) > 0


def test_new_game_and_load_clear_the_smoke(game, tower_config, assets):
    smoky(game, tower_config, assets)
    game._save_game()
    game._start_new_game()
    assert not game.shot_smoke.puffs
    assert not game.shot_smoke.trail
    smoky(game, tower_config, assets)
    game._save_game()
    game._load_game()
    assert not game.shot_smoke.puffs
    assert not game.shot_smoke.trail


def test_the_menu_demo_smokes_and_starts_each_run_clear(assets, tower_config):
    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    demo = MenuDemo(tilemap, assets, tower_config, (1280, 720), random.Random(1))
    assert not demo.shot_smoke.puffs
    assert not demo.shot_smoke.trail
    smoky(demo, tower_config, assets)
    demo._start_run()
    assert not demo.shot_smoke.puffs
    assert not demo.shot_smoke.trail


def test_reduce_flashing_leaves_the_smoke(game, tower_config, assets):
    smoky(game, tower_config, assets)
    game.set_toggle("reduce_flashing", True)
    surface = pygame.Surface((1280, 720))
    surface.fill(GROUND)
    game.camera.center_on((800, 700))
    game.shot_smoke.draw(surface, game.camera, game.time_ms)
    assert changed(surface) > 0


def test_the_smoke_is_not_in_the_save(game, tower_config, assets):
    smoky(game, tower_config, assets)
    launcher = game.towers[-1]
    saved = launcher.bullets[0].to_save(game)
    assert list(saved) == [
        "kind",
        "level",
        "damage",
        "position",
        "angle",
        "target",
        "target_position",
    ]
    assert "smoke" not in json.dumps(saved)


@pytest.mark.slow
def test_the_run_is_the_same_with_and_without_smoke(assets, tower_config):
    """Two equal demo runs, one showing no smoke, tick by tick."""
    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    demos = [
        MenuDemo(tilemap, assets, tower_config, (1280, 720), random.Random(4))
        for _ in range(2)
    ]
    demos[1].shot_smoke = None
    smoked = 0
    for _ in range(1500):
        states = []
        for demo in demos:
            demo._tick()
            state = demo.game_state
            states.append(
                (
                    state.time_ms,
                    state.money,
                    [(e.id, e.hp, tuple(e.position)) for e in demo.enemies],
                    [(t.hp, t.kills, t.damage_dealt) for t in demo.towers],
                    [tuple(shot.position) for shot in demo.shots()],
                )
            )
        assert states[0] == states[1]
        smoked += len(demos[0].shot_smoke.puffs) + len(demos[0].shot_smoke.trail)
    assert smoked > 0
    assert math.isfinite(states[0][0])
