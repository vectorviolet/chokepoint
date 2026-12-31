"""The "this way" arrow, drawn over the map: the air strike's aiming line
(ui.strike_aim) and the enemies' ways (ui.path_arrows)."""

import pygame
from pygame.math import Vector2
from pygamine import Camera

from gameplay.strike_route import side_of

ARROW_COLOR = (255, 255, 255, 190)


def arrow_image(
    heading: Vector2,
    size: float,
    edge: tuple[int, int, int, int] | None = None,
    edge_width: int = 1,
    color: tuple[int, int, int, int] = ARROW_COLOR,
) -> pygame.Surface:
    """One arrow `size` px long pointing along the unit vector `heading`, in the
    middle of a surface of its own. `edge`: the color of a line around it, for
    arrows that lie on the bare ground."""
    along = heading * size
    side = side_of(along) * 0.7
    side_px = 2 * int(size) + 4
    image = pygame.Surface((side_px, side_px), pygame.SRCALPHA)
    tip = Vector2(side_px / 2, side_px / 2) + along / 2
    tail = tip - along
    corners = [tip, tail - side, tail + along * 0.35, tail + side]
    pygame.draw.polygon(image, color, corners)
    if edge is not None:
        pygame.draw.polygon(image, edge, corners, edge_width)
    return image


def map_rect(camera: Camera, map_size: tuple[int, int]) -> pygame.Rect:
    """The map on screen: what arrows are clipped to."""
    left, top = camera.world_to_screen((0, 0))
    right, bottom = camera.world_to_screen(map_size)
    return pygame.Rect(
        round(left), round(top), round(right - left), round(bottom - top)
    )
