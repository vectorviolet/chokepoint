"""Where turrets and muzzle flashes are drawn (#305): the turret's body on the
platform's center, the flash at its barrel's tip. Measured on the drawn pixels,
the barrel pointing right."""

import itertools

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


def center_of_mass(image) -> Vector2:
    """Of what shows, from the picture's top left corner."""
    width = image.get_width()
    alphas = pygame.image.tobytes(image, "RGBA")[3::4]
    total, x, y = 0, 0.0, 0.0
    for i, alpha in enumerate(alphas):
        if alpha:
            total += alpha
            x += alpha * (i % width + 0.5)
            y += alpha * (i // width + 0.5)
    return Vector2(x, y) / total


@pytest.mark.parametrize("kind", SHIFTS)
def test_the_picture_is_the_sprite_drawn_forward_of_the_towers_center(
    tower_config, assets, kind
):
    tower = make_tower(tower_config, assets, *kind)
    picture = tower.image
    sprite = assets.get_image("tower_{}_lvl{}".format(*kind))
    seen = sprite.get_bounding_rect()
    want = seen.move(-32 + SHIFTS[kind], -32)  # from the tower's center
    middle = Vector2(picture.get_size()) / 2
    got = picture.get_bounding_rect()
    assert got.move(-middle).topleft == want.topleft
    assert got.size == want.size


@pytest.mark.parametrize("kind", SHIFTS)
def test_position_and_rect_stay_however_it_turns(tower_config, assets, kind):
    tower = make_tower(tower_config, assets, *kind)
    center = Vector2(5 * 64 + 32, 5 * 64 + 32)
    for angle in range(-180, 180, 14):
        turn(tower, angle)
        assert tower.position == center
        assert tower.rect.center == center
        assert tower.platform.rect.center == center


def turn(tower, angle) -> None:
    tower.barrel_angle = angle
    tower.rotate_to_angle_cached(angle)


# Mean px on the screen that a turret's drawn body may be off from one 2 degree
# step to the next. Turned by pygame alone, a 64 px sprite with no shift had
# 0.26, 0.61 and 0.51 at these zooms (the shifted pictures of the first version
# up to twice as much). At 1.5 the scaled picture's place is still rounded.
WOBBLE = {1.0: 0.12, 1.5: 0.5, 2.0: 0.14}


@pytest.mark.parametrize("zoom", WOBBLE)
@pytest.mark.parametrize("kind", SHIFTS)
def test_a_turning_turret_doesnt_wobble(tower_config, assets, kind, zoom):
    tower = make_tower(tower_config, assets, *kind)
    camera = Camera(pygame.Rect(0, 0, 640, 360), 3008, 2176)
    camera.scale = zoom
    camera.center_on(tower.position)
    at = camera.world_to_screen(tower.position)
    arm = center_of_mass(tower.image) - Vector2(tower.image.get_size()) / 2
    off = []
    for angle in range(-180, 180, 2):
        turn(tower, angle)
        corner = entity_box(camera, tower).topleft
        drawn = corner + center_of_mass(tower.image) * zoom
        off.append(drawn - at - arm.rotate(angle) * zoom)
    steps = [(b - a).length() for a, b in itertools.pairwise(off)]
    assert sum(steps) / len(steps) < WOBBLE[zoom]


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
    turn(tower, 90)
    camera = Camera(pygame.Rect(0, 0, 640, 360), 3008, 2176)
    camera.center_on(tower.position)
    box = entity_box(camera, tower)
    assert box.center == camera.world_to_screen(tower.position)
    assert box.size == tower.image.get_size()
    (_, platform_at), (turret, turret_at) = tower.flash_parts()
    assert platform_at == turret_at == tower.position
    assert turret is tower.image
