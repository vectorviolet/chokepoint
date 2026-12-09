"""What every shot (a tower's projectile, flash or bomb, a tank's shell or
flash) shares: leaving its owner's `bullets` list, and the map's edge."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.protocols import IGameContext


def discard_shot(bullets: list, shot) -> None:
    """Removes `shot` from its owner's `bullets` if it is still there (a shot
    can be told to go twice, or already be gone with its owner)."""
    if shot in bullets:
        bullets.remove(shot)


def is_out_of_bounds(position, ctx: "IGameContext") -> bool:
    """Whether `position` (world) is outside the map."""
    return (
        position.x < 0
        or position.x > ctx.map_width
        or position.y < 0
        or position.y > ctx.map_height
    )
