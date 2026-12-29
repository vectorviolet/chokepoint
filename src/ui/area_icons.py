"""The white icons of the area selection's actions (#294), for the menu's buttons and
the badges on the map."""

from __future__ import annotations

import pygame
from pygamine import AssetManager

from gameplay.area import CLEAR, REPAIR, SELL, UPGRADE
from ui.dark_widgets import WHITE, BinButton

# The game's own icons; the bin is drawn, like the Play page's.
_ASSETS = {UPGRADE: "btn_upgrade", REPAIR: "icon_repair", SELL: "btn_sell"}


def action_icon(assets: AssetManager, action: str, size: int) -> pygame.Surface:
    """`action`'s icon in a square of `size` px (not cached)."""
    if action == CLEAR:
        return _bin(size)
    image = assets.get_image(_ASSETS[action])
    ratio = size / max(image.get_size())
    width, height = (max(1, round(side * ratio)) for side in image.get_size())
    square = pygame.Surface((size, size), pygame.SRCALPHA)
    icon = pygame.transform.smoothscale(image, (width, height))
    square.blit(icon, icon.get_rect(center=square.get_rect().center))
    return square


def _bin(size: int) -> pygame.Surface:
    big = pygame.Surface((256, 256), pygame.SRCALPHA)
    for line in BinButton.LINES:
        # its lines fill 13..51 of their 64 px box: grown to fill the square
        points = [((x - 32) * 6 + 128, (y - 32) * 6 + 128) for x, y in line]
        pygame.draw.lines(big, WHITE, False, points, 26)
        for point in points:
            pygame.draw.circle(big, WHITE, point, 13)
    return pygame.transform.smoothscale(big, (size, size))
