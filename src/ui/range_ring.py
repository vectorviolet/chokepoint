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
# A zoom or a new tower type is a new key; the oldest entries go once the
# rings together are over MAX_CACHED_RING_BYTES (4 bytes a pixel), and a ring
# that alone is over it (a huge range at the highest zoom) is drawn each time,
# as before the cache.
# The size is set by the worst case: at the highest zoom (2.0) every ground
# tower type and level on the map (6 rings, 19.9 MiB) plus the placement
# cursor's ring of each of the 3 ground types in both colors (green, and red
# over a tile that can't be built on; its outline is wider, so these are
# separate entries: 15.6 MiB), 35.5 MiB; 48 MiB leaves room for a longer
# range. Over that the cache would be rebuilt every frame (an LRU cycled in
# order evicts each ring just before it is drawn again), which cost 40-60 ms
# a frame at the highest zoom. tests/test_placement_ranges.py fails if the
# rings of the shipped towers stop fitting.
MAX_CACHED_RING_BYTES = 48 * 1024 * 1024
_ring_cache: OrderedDict[tuple, pygame.Surface] = OrderedDict()
_ring_cache_bytes = 0


def _ring_bytes(radius: int) -> int:
    return (radius * 2) ** 2 * 4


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
        _remember(key, ring, _ring_bytes(radius))
    else:
        _ring_cache.move_to_end(key)
    surface.blit(
        ring, (center[0] - radius, center[1] - radius), special_flags=ALPHA_BLIT
    )


def _remember(key: tuple, ring: pygame.Surface, size: int) -> None:
    global _ring_cache_bytes
    if size > MAX_CACHED_RING_BYTES:
        return
    _ring_cache[key] = ring
    _ring_cache_bytes += size
    while _ring_cache_bytes > MAX_CACHED_RING_BYTES:
        old_key, _ = _ring_cache.popitem(last=False)
        _ring_cache_bytes -= _ring_bytes(old_key[0])


def clear_cache() -> None:
    """Forgets every cached ring (tests)."""
    global _ring_cache_bytes
    _ring_cache.clear()
    _ring_cache_bytes = 0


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
