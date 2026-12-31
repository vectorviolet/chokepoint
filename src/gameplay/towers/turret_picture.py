"""The picture of a ground tower's turret (#305), pointing right.

The tower's center is always the picture's center: a turret drawn forward of it
gets room at its back. So the turret turns around the tower like any other
sprite; moving the picture instead would round its place to whole pixels at every
step, which shows as a wobble, twice as large at zoom 2. The room is cut down to
what the turret needs, so a turned picture isn't larger than before.

A missile launcher's picture is the empty launcher and the missiles in its
`loaded` slots. Every set of loaded slots has one picture, shared by all
launchers and equally large, so nothing moves when a missile leaves.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

import pygame

from gameplay.towers.turret_shape import turret_shape

if TYPE_CHECKING:
    from pygamine import AssetManager

# (the turret's or empty launcher's sprite, its loaded slots) -> its picture
_pictures: dict[tuple[pygame.Surface, tuple[bool, ...]], pygame.Surface] = {}


def full_load(tower_type: int, level: int) -> tuple[bool, ...]:
    """Every slot loaded; empty for a turret without missiles."""
    return (True,) * len(turret_shape(tower_type, level).slots)


def turret_picture(
    assets: AssetManager,
    tower_type: int,
    level: int,
    loaded: tuple[bool, ...] | None = None,
) -> pygame.Surface:
    """The shared picture of a turret; `loaded` is one flag per missile slot
    (None: all of them)."""
    if loaded is None:
        loaded = full_load(tower_type, level)
    key = (assets.get_image(_sprite_key(tower_type, level)), loaded)
    picture = _pictures.get(key)
    if picture is None:
        picture = _pictures[key] = compose_turret(
            assets.get_image, tower_type, level, loaded
        )
    return picture


def compose_turret(
    get_image: Callable[[str], pygame.Surface],
    tower_type: int,
    level: int,
    loaded: tuple[bool, ...],
) -> pygame.Surface:
    """Draws a turret's picture from the sprites `get_image` gives per key."""
    shape = turret_shape(tower_type, level)
    turret = (get_image(_sprite_key(tower_type, level)), (shape.shift, 0.0))
    parts = [turret]
    if shape.slots:
        missile = get_image(f"bullet_{tower_type}_lvl{level}")
        parts += [(missile, shape.slot(i)) for i in range(len(shape.slots))]
    half_width, half_height = _half_size(parts)
    picture = pygame.Surface((2 * half_width, 2 * half_height), pygame.SRCALPHA)
    shown = [parts[0], *(p for p, there in zip(parts[1:], loaded) if there)]
    if shape.covers_within:
        shown.reverse()
    for image, (x, y) in shown:
        center = (half_width + round(x), half_height + round(y))
        picture.blit(image, image.get_rect(center=center))
    return picture


def _sprite_key(tower_type: int, level: int) -> str:
    key = f"tower_{tower_type}_lvl{level}"
    return f"{key}_empty" if turret_shape(tower_type, level).slots else key


def _half_size(parts: list) -> tuple[int, int]:
    """How far the parts reach from the tower's center, to either side."""
    width = height = 0
    for image, (x, y) in parts:
        seen = image.get_bounding_rect()
        seen.move_ip(-(image.get_width() // 2), -(image.get_height() // 2))
        seen.move_ip(round(x), round(y))
        width = max(width, -seen.left, seen.right)
        height = max(height, -seen.top, seen.bottom)
    return math.ceil(width), math.ceil(height)
