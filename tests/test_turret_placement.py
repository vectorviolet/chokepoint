"""Where turrets and muzzle flashes are drawn (#305): the turret's body on the
platform's center, the flash at its barrel's tip. Measured on the drawn pixels,
the barrel pointing right."""

import pygame
import pytest
from pygame.math import Vector2

from gameplay.towers import GROUND_TOWER_TYPES, TowerFactory
from gameplay.towers.turret_shape import turret_shape
from ui.debug_borders import entity_box
from pygamine import Camera
from gameplay.combat.projectile import MuzzleFlash

GUN, MISSILE, CANNON = GROUND_TOWER_TYPES
SHIFTS = {
    (GUN, 1): 4,
    (MISSILE, 1): 0,
    (MISSILE, 2): 0,
    (MISSILE, 3): 12,
    (CANNON, 1): 10,
    (CANNON, 2): 10,
}
FIRING = [(GUN, 1, 0), (CANNON, 1, 3), (CANNON, 2, 3)]  # type, level, gap


class Target:
    id = 1
    position = Vector2(900, 352)


def make_tower(tower_config, assets, tower_type, level):
    return TowerFactory.create(
        tower_type, 5, 5, tower_config, assets, None, map_width=3008, level=level
    )


def world_mask(entity) -> pygame.Mask:
    """The solid pixels of a sprite as drawn at zoom 1, in world px."""
    mask = pygame.Mask((768, 768))
    image = entity.image
    corner = image.get_rect(center=entity.rect.center).topleft
    mask.draw(pygame.mask.from_surface(image, 127), corner)
    return mask


def columns(mask, x) -> list[int]:
    return [y for y in range(mask.get_size()[1]) if mask.get_at((x, y))]


def bounds(mask) -> pygame.Rect:
    rects = mask.get_bounding_rects()
    return rects[0].unionall(rects[1:])


@pytest.mark.parametrize("kind", SHIFTS)
def test_the_turret_is_drawn_forward_of_a_position_that_stays(
    tower_config, assets, kind
):
    tower = make_tower(tower_config, assets, *kind)
    center = Vector2(5 * 64 + 32, 5 * 64 + 32)
    assert tower.position == center
    assert tower.rect.center == center + Vector2(SHIFTS[kind], 0)  # not yet aimed
    for angle in range(-180, 180, 14):
        tower.rotate_to_angle_cached(angle)
        want = center + Vector2(SHIFTS[kind], 0).rotate(angle)
        assert (tower.rect.center - want).length() <= 0.71  # whole pixels
        assert tower.position == center
        assert tower.platform.rect.center == center


def test_the_shift_follows_upgrade_repair_and_load(tower_config, assets):
    tower = make_tower(tower_config, assets, MISSILE, 2)
    tower.rotate_to_angle_cached(90)
    tower.upgrade()
    assert tower.rect.center == tower.position + Vector2(12, 0)  # unrotated again
    tower.rotate_to_angle_cached(90)
    assert tower.rect.center == tower.position + Vector2(0, 12)
    saved = tower.to_save()
    assert saved["position"] == [tower.position.x, tower.position.y]
    tower.hp = 0
    tower.repair()
    assert tower.rect.center == tower.position + Vector2(12, 0)
    loaded = make_tower(tower_config, assets, MISSILE, 3)
    loaded.restore(saved)
    assert loaded.rect.center == loaded.position + Vector2(12, 0)


@pytest.mark.parametrize("level", [1, 2])
def test_the_cannons_body_is_centered_on_the_platform(tower_config, assets, level):
    tower = make_tower(tower_config, assets, CANNON, level)
    turret = world_mask(tower)
    left = bounds(turret).left
    # The body ends where the picture gets as thin as the barrels.
    tall = [x for x in range(left, left + 64) if len(columns(turret, x)) > 28]
    assert (tall[0] + tall[-1]) / 2 == pytest.approx(tower.position.x, abs=4)


@pytest.mark.parametrize(("tower_type", "level", "gap"), FIRING)
def test_a_flash_starts_at_its_barrels_tip(
    tower_config, assets, tower_type, level, gap
):
    tower = make_tower(tower_config, assets, tower_type, level)
    turret = world_mask(tower)
    tip = bounds(turret).right  # the first column past the barrel
    assert tip == tower.position.x + turret_shape(tower_type, level).tip
    flashes = [
        MuzzleFlash(Target, tower, pos, deals, 0.0)
        for pos, deals in tower._muzzle_positions()
    ]
    for flash in flashes:
        assert bounds(world_mask(flash)).left - tip == gap


@pytest.mark.parametrize("kind", [(GUN, 1), (CANNON, 2)])
def test_twin_flashes_are_in_line_with_their_barrels(tower_config, assets, kind):
    tower = make_tower(tower_config, assets, *kind)
    turret = world_mask(tower)
    rows = columns(turret, bounds(turret).right - 2)
    middle = tower.position.y
    barrels = [
        sum(side) / len(side) + 0.5  # a pixel's center
        for side in ([y for y in rows if y >= middle], [y for y in rows if y < middle])
    ]
    positions = [pos.y for pos, _ in tower._muzzle_positions()]
    assert positions == pytest.approx(barrels, abs=0.5)


def test_the_barrel_tip_follows_the_drawn_barrel(tower_config, assets):
    tower = make_tower(tower_config, assets, CANNON, 1)
    tower.barrel_angle = 90
    assert tower.barrel_tip() == tower.position + Vector2(0, 37)


def test_f2_and_the_hit_flash_use_the_turret_as_drawn(tower_config, assets):
    tower = make_tower(tower_config, assets, CANNON, 2)
    tower.rotate_to_angle_cached(90)
    camera = Camera(pygame.Rect(0, 0, 640, 360), 3008, 2176)
    camera.center_on(tower.position)
    turret = tower.position + Vector2(0, 10)
    assert entity_box(camera, tower).center == camera.world_to_screen(turret)
    (_, platform_at), (_, turret_at) = tower.flash_parts()
    assert (platform_at, turret_at) == (tower.position, turret)
