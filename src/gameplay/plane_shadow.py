"""Where a plane's shadow lies, for the air strike's planes and the enemy's."""

import pygame
from pygame.math import Vector2

# World px from a plane's center to the top left of its shadow while it flies right.
SHADOW_OFFSET = Vector2(-20, 20)


def shadow_center(plane: Vector2, shadow: pygame.Surface) -> Vector2:
    """The center (world) of the shadow of a plane at `plane`, whichever way it
    flies. `shadow`: the shadow's picture, unturned."""
    return plane + SHADOW_OFFSET + Vector2(shadow.get_size()) / 2
