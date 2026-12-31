"""The ground towers' painter (ui.tower_painter, issue #303) draws each platform
and turret exactly as the tower's own draw() does, at every zoom and scroll, all
platforms under all turrets (#305), and keeps nothing it shouldn't."""

import gc
import random
import weakref
from types import SimpleNamespace

import pygame
import pytest
from pygame.math import Vector2

from gameplay.battle import BattleSimulation, world_in_view
from gameplay.combat.projectile import MuzzleFlash, Projectile
from gameplay.menu_demo import MenuDemo
from gameplay.tilemap import Tilemap
from gameplay.towers import GROUND_TOWER_TYPES, PLANE_TYPE, TowerFactory
from pygamine import Camera
from ui import tower_painter
from ui.hit_feedback import FLASH_MS, HitFeedback
from ui.tower_painter import SPRITE_REACH, TowerPainter

VIEW = (640, 360)
ROWS, COLS = 16, 24
MAP = (COLS * 64, ROWS * 64)
ZOOMS = (0.5, 0.638, 0.7, 0.9, 1.0, 1.1, 1.37, 2.0)
BACKGROUND = (70, 110, 60)


def make_tower(tower_config, assets, tower_type, row, col, level=1):
    return TowerFactory.create(
        tower_type, row, col, tower_config, assets, None, map_width=MAP[0], level=level
    )


class Battle(BattleSimulation):
    """Only what drawing the ground towers reads."""

    def __init__(self, towers):
        self.towers = towers
        self.enemies = []
        self.game_state = SimpleNamespace(selected_tower=None)
        self.hit_feedback = HitFeedback(rng=random.Random(1))


def crowd(tower_config, assets, rng):
    """A tower on every tile: every type and level, barrels every way, wrecks,
    planes in between, shots and flashes in the air."""
    towers = []
    enemy = SimpleNamespace(id=1, position=Vector2(700, 500))
    for row in range(ROWS):
        for col in range(COLS):
            tower_type = rng.choice(GROUND_TOWER_TYPES)
            level = rng.randint(1, tower_config.max_level(tower_type))
            tower = make_tower(tower_config, assets, tower_type, row, col, level)
            if rng.random() < 0.8:
                turn(tower, rng.uniform(-180, 180))
            if tower_type == 2 and rng.random() < 0.7:  # some of its missiles gone
                launch(tower, enemy, rng)
            if rng.random() < 0.1:
                tower.hp = 0
            if rng.random() < 0.1:
                tip = tower.position + Vector2(26, 0).rotate(rng.uniform(0, 360))
                shot = Projectile if tower_type == 2 else MuzzleFlash
                args = (enemy, tower) if tower_type == 2 else (enemy, tower, tip)
                tower.bullets.append(shot(*args))
            towers.append(tower)
        towers.append(make_tower(tower_config, assets, PLANE_TYPE, row, 0))
    return towers


def launch(launcher, enemy, rng):
    """One or both missiles launched, some still leaving, some further off."""
    for _ in range(rng.randint(1, 2)):
        launcher._launch_missile(enemy)
        missile = launcher.bullets[-1]
        along = Vector2(1, 0).rotate(launcher.barrel_angle)
        missile.position += along * rng.uniform(0, 120)
        missile.rect.center = missile.position


def turn(tower, angle):
    tower.barrel_angle = angle
    tower.rotate_to_angle_cached(angle)


@pytest.fixture
def battle(tower_config, assets):
    return Battle(crowd(tower_config, assets, random.Random(5)))


def camera_at(zoom, center) -> Camera:
    camera = Camera(pygame.Rect(0, 0, *VIEW), *MAP)
    camera.scale = zoom
    camera.center_on(center)
    return camera


def canvas() -> pygame.Surface:
    surface = pygame.Surface(VIEW)
    surface.fill(BACKGROUND)
    surface.set_clip(pygame.Rect(0, 0, *VIEW).inflate(-20, -30))
    return surface


def one_by_one(battle, camera) -> bytes:
    """The picture drawn plainly: each sprite through the camera, layer by
    layer, each from the top left."""
    surface = canvas()
    ground = [t for t in battle.towers if not t.is_flying]
    ground.sort(key=lambda t: (t.row, t.col))
    standing = [t for t in ground if not t.is_destroyed()]
    selected = battle.game_state.selected_tower
    for tower in ground:
        camera.draw(surface, tower.platform)
    if any(t is selected for t in standing):
        selected.draw_range(surface, camera)
    for tower in ground:
        if not tower.is_destroyed():
            camera.draw(surface, tower)
        if battle.hit_feedback is not None:
            battle.hit_feedback.draw_flash(surface, camera, tower)
    seen = world_in_view(surface, camera)
    under = {
        id(shot)
        for tower in ground
        for shot in tower.bullets
        if tower.tower_type == 2 and tower.is_covering(shot)
    }
    for tower in battle.towers:  # a launcher over its own missiles
        leaving = [
            shot
            for shot in tower.bullets
            if id(shot) in under and seen.colliderect(shot.rect)
        ]
        for shot in leaving:
            camera.draw(surface, shot)
        if leaving:
            camera.draw(surface, tower)
            if battle.hit_feedback is not None:
                battle.hit_feedback.draw_flash(surface, camera, tower, turret_only=True)
    for tower in battle.towers:
        for shot in tower.bullets:
            if id(shot) not in under:
                camera.draw(surface, shot)
    return pygame.image.tobytes(surface, "RGB")


def painted(battle, camera) -> bytes:
    surface = canvas()
    battle._draw_ground_towers(surface, camera)
    return pygame.image.tobytes(surface, "RGB")


@pytest.mark.parametrize("zoom", ZOOMS)
def test_the_picture_is_the_one_drawn_tower_by_tower(battle, zoom):
    rng = random.Random(9)
    for tower in rng.sample(battle.towers, 40):
        battle.hit_feedback.target_hit(tower, tower.position)
    seen = set()
    for _ in range(6):
        battle.game_state.selected_tower = rng.choice(battle.towers)
        camera = camera_at(zoom, (rng.uniform(0, MAP[0]), rng.uniform(0, MAP[1])))
        picture = painted(battle, camera)
        assert picture == one_by_one(battle, camera)
        assert picture == painted(battle, camera)  # the second time from what is kept
        seen.add(picture)
    assert len(seen) > 1  # it did scroll


@pytest.mark.parametrize("zoom", ZOOMS)
def test_a_tower_looks_as_its_own_draw_shows_it(battle, zoom):
    """Towers far enough apart that none reaches another."""
    battle.towers[:] = [
        t for t in battle.towers if not t.is_flying and t.row % 3 == t.col % 3 == 1
    ]
    for tower in battle.towers:
        tower.bullets.clear()
    for center in ((400, 300), (701, 533)):
        camera = camera_at(zoom, center)
        surface = canvas()
        for tower in battle.towers:
            tower.draw(battle.game_state, camera, surface)
        assert painted(battle, camera) == pygame.image.tobytes(surface, "RGB")


def test_a_selected_towers_ring_is_under_its_turret(tower_config, assets):
    tower = make_tower(tower_config, assets, 3, 5, 5, level=2)
    turn(tower, 50)
    battle = Battle([tower])
    battle.game_state.selected_tower = tower
    camera = camera_at(1.0, tower.position)
    surface = canvas()
    tower.draw(battle.game_state, camera, surface)
    assert painted(battle, camera) == pygame.image.tobytes(surface, "RGB")


def test_a_later_neighbor_covers_neither_barrel_nor_flash(tower_config, assets):
    cannon = make_tower(tower_config, assets, 3, 5, 5, level=2)
    turn(cannon, 0)
    flash = MuzzleFlash(
        SimpleNamespace(id=1, position=Vector2(700, 352)),
        cannon,
        cannon._muzzle_positions()[0][0],
        angle=0.0,
    )
    cannon.bullets.append(flash)
    neighbor = make_tower(tower_config, assets, 1, 5, 6)
    neighbor.hp = 0  # a wreck: the platform alone
    camera = camera_at(1.0, cannon.position)
    alone = Battle([cannon])
    both = Battle([cannon, neighbor])
    pictures = []
    for battle in (alone, both):
        surface = canvas()
        battle._draw_ground_towers(surface, camera)
        pictures.append(surface)
    at = camera.world_to_screen
    barrel = at(cannon.position + Vector2(35, 6))  # past the tile's edge (32)
    fire = at(flash.position)
    for x, y in (barrel, fire):
        point = (int(x), int(y))
        assert pictures[0].get_at(point) == pictures[1].get_at(point)


def test_the_picture_follows_every_change_to_the_towers(battle, tower_config, assets):
    camera = camera_at(0.7, (700, 500))
    towers = battle.towers
    middle = [t for t in towers if not t.is_flying and t.row == 8 and t.col > 5]

    def sell():
        towers.remove(middle[0])

    def build_in_its_place():
        new = make_tower(tower_config, assets, 1, 8, middle[0].col)
        towers[towers.index(middle[1])] = new  # the list keeps its length

    def wreck():
        middle[2].hp = 0

    def repair():
        middle[2].repair()

    def upgrade():
        cannon = make_tower(tower_config, assets, 3, middle[0].row, middle[0].col)
        towers.append(cannon)
        painted(battle, camera)
        cannon.set_level(2)

    def aim():
        for tower in middle[3:]:
            turn(tower, 33)

    before = painted(battle, camera)
    for change in (sell, build_in_its_place, wreck, repair, upgrade, aim):
        change()
        after = painted(battle, camera)
        assert after == one_by_one(battle, camera), change.__name__
        assert after != before, change.__name__
        before = after


def test_flashing_ids_are_the_targets_a_flash_is_drawn_on(battle):
    hits = battle.hit_feedback
    old, new, rest = battle.towers[:3]
    hits.target_hit(old, old.position)
    hits.update(FLASH_MS)
    hits.target_hit(new, new.position)
    assert hits.flashing_ids() == {id(new)}
    assert [hits.is_flashing(t) for t in (old, new, rest)] == [False, True, False]
    hits.reduce_flashing = True
    assert hits.flashing_ids() == set()


def test_no_tower_sprite_reaches_past_the_margin(tower_config, assets):
    """What is skipped as out of view must be out of view at any angle."""
    for tower_type in GROUND_TOWER_TYPES:
        for level in range(1, tower_config.max_level(tower_type) + 1):
            tower = make_tower(tower_config, assets, tower_type, 0, 0, level)
            for sprite in (tower, tower.platform):
                reach = Vector2(sprite.image.get_size()).length() / 2
                reach += (sprite.rect.center - tower.position).length()
                assert reach < SPRITE_REACH


# ── what it keeps ────────────────────────────────────────────────────────────


def test_scaled_sprites_are_kept_for_one_zoom_and_within_the_bound(battle, monkeypatch):
    battle.hit_feedback = None
    painted(battle, camera_at(0.7, (700, 500)))
    painter = battle._tower_painter
    first = painter.scaled_bytes
    assert 0 < first <= tower_painter.MAX_SCALED_BYTES
    painted(battle, camera_at(0.7, (720, 500)))
    painted(battle, camera_at(0.5, (700, 500)))
    kept = [sprite for sprite, *_ in painter._scaled.values()]
    size = sum(s.get_width() * s.get_height() * s.get_bytesize() for s in kept)
    assert painter.scaled_bytes == size  # the first zoom's are gone

    monkeypatch.setattr(tower_painter, "MAX_SCALED_BYTES", first // 5)
    camera = camera_at(0.7, (700, 500))
    assert painted(battle, camera) == one_by_one(battle, camera)
    assert painter.scaled_bytes <= first // 5


def test_a_still_view_scales_nothing_again(battle, monkeypatch):
    battle.towers[:] = [t for t in battle.towers if not t.bullets]
    camera = camera_at(0.7, (700, 500))
    painted(battle, camera)
    monkeypatch.setattr(TowerPainter, "_scale_sprite", None)
    painted(battle, camera)


def test_the_painter_doesnt_keep_its_battle_alive(assets, tower_config):
    tilemap = Tilemap("assets/maps/tiled_tilemap.tmx")
    demo = MenuDemo(tilemap, assets, tower_config, VIEW, random.Random(1))
    demo.draw(pygame.Surface(VIEW))
    painter, gone = demo._tower_painter, weakref.ref(demo)
    assert painter is not None
    del demo
    gc.collect()
    assert gone() is None
