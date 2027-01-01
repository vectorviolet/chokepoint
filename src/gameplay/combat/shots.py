"""What every shot (a tower's projectile, flash or bomb, a tank's shell or
flash) shares: leaving its owner's `bullets` list, the map's edge, and
reading a saved shot's values (which rejects a damaged or hand-edited one)."""

from typing import TYPE_CHECKING

from pygame.math import Vector2

if TYPE_CHECKING:
    from domain.protocols import IGameContext


def discard_shot(bullets: list, shot) -> None:
    """Removes `shot` from its owner's `bullets` if it is still there (a shot
    can be told to go twice, or already be gone with its owner)."""
    if shot in bullets:
        bullets.remove(shot)


# Far past any map or game value; keeps a hand-edited number from
# overflowing pygame's rects later on.
MAX_SAVED_VALUE = 1e7


def saved_number(value) -> float:
    """`value` if it is a plain finite number of a sane size, else ValueError."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"not a number: {value!r}")
    if not abs(value) <= MAX_SAVED_VALUE:  # also NaN
        raise ValueError(f"out of range: {value!r}")
    return value


def saved_amount(value) -> int:
    """A saved damage: a whole number, 0 or more."""
    if not isinstance(value, int) or saved_number(value) < 0:
        raise ValueError(f"not a whole number of 0 or more: {value!r}")
    return value


def saved_point(value) -> Vector2:
    """A saved [x, y]."""
    x, y = value
    return Vector2(saved_number(x), saved_number(y))


def saved_size(value) -> float:
    """A saved number that can't be negative (a radius, an age)."""
    number = saved_number(value)
    if number < 0:
        raise ValueError(f"negative: {value!r}")
    return number


def is_over_map(enemy, ctx) -> bool:
    """Whether `enemy` is in play: an enemy plane outside the map (on its way to the
    edge, or past it) isn't seen, aimed at or picked. Walking enemies always are.
    `ctx` is anything with the map's size, the tilemap too."""
    return not enemy.is_flying or not is_out_of_bounds(enemy.position, ctx)


def is_out_of_bounds(position, ctx: "IGameContext") -> bool:
    """Whether `position` (world) is outside the map."""
    return (
        position.x < 0
        or position.x > ctx.map_width
        or position.y < 0
        or position.y > ctx.map_height
    )
