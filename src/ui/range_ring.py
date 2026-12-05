"""The range ring drawn around a selected tower and under the placement
cursor: a translucent gray disc out to the tower's range with a colored
outline. A tower with a blind spot (the heavy cannon's minimum range,
issue #11) gets a hole in the disc out to that radius, edged by a thin
ring in the same color, so the area it can't shoot at reads as uncovered.
"""

from collections import OrderedDict

import pygame
from pygamine import ALPHA_BLIT

FILL = (128, 128, 128, 120)
CLEAR = (0, 0, 0, 0)
BLIND_SPOT_WIDTH = 2  # px; the inner ring stays thinner than the outer one
# Rings drawn lately, by (radius, outline, width, min_radius): the ring under
# the placement cursor is the same surface every frame, so it is built once.
# A zoom or a new tower type is a new key; the oldest entry goes past the cap.
MAX_CACHED_RINGS = 8
_ring_cache: OrderedDict[tuple, pygame.Surface] = OrderedDict()


def draw_range_ring(
    surface: pygame.Surface,
    center,
    radius: int,
    outline: tuple,
    width: int,
    min_radius: int = 0,
) -> None:
    """Blit a ring of `radius` screen px centered on `center`, outlined in
    `outline` `width` px wide, with a blind spot out to `min_radius` (none
    when 0)."""
    if radius <= 0:
        return
    key = (radius, outline, width, min_radius)
    ring = _ring_cache.get(key)
    if ring is None:
        ring = _make_ring(radius, outline, width, min_radius)
        _ring_cache[key] = ring
        if len(_ring_cache) > MAX_CACHED_RINGS:
            _ring_cache.popitem(last=False)
    else:
        _ring_cache.move_to_end(key)
    surface.blit(
        ring, (center[0] - radius, center[1] - radius), special_flags=ALPHA_BLIT
    )


def _make_ring(
    radius: int, outline: tuple, width: int, min_radius: int
) -> pygame.Surface:
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    mid = (radius, radius)
    pygame.draw.circle(surf, FILL, mid, radius, 0)
    if 0 < min_radius < radius:
        # Drawing on an SRCALPHA surface replaces pixels, so this cuts a
        # transparent hole in the disc rather than blending into it.
        pygame.draw.circle(surf, CLEAR, mid, min_radius, 0)
        pygame.draw.circle(surf, outline, mid, min_radius, BLIND_SPOT_WIDTH)
    pygame.draw.circle(surf, outline, mid, radius, width)
    return surf
