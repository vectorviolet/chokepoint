"""The merged range area shown while a tower is being placed (#225, #226):
the ranges of all the given ground towers as one light white tint that is no
stronger where ranges overlap, with one thin white edge around the outside. A
tower's blind spot (the heavy cannon's minimum range) is a gap, with an edge,
only where no other tower covers it.

Built on pygame masks (bit sets, so overlaps cost nothing and the result is
exact), then cached as one translucent surface. The cache is rebuilt only
when something it depends on changes: a tower's place or range, a tower
added or removed, the zoom, the view size, or the camera leaving the part of
the map the cache covers. The surface is built in zoomed map pixels (a
tower's center is its map position times the zoom, rounded), so panning by
whole pixels moves it without a rebuild; it covers the view plus a margin
(MARGIN_FRACTION of the view on each side) so a pan rebuilds only after it
has moved that far.

Memory: the cached surface is (1 + 2 * MARGIN_FRACTION)^2 = 1.96 times the
view, 4 bytes a pixel: 15.5 MiB for a 1920x1080 view (62.0 MiB for 4K).
Besides it, at most MAX_CACHED_DISC_BYTES (4 MiB) of disc masks and the masks
of one build, a bit a pixel (about 2 MiB for 1080p), which are freed after it.
"""

import math
from collections import OrderedDict

import pygame
from pygamine import ALPHA_BLIT

TINT = (255, 255, 255, 60)
EDGE = (255, 255, 255, 220)
CLEAR = (0, 0, 0, 0)
# The edge is the area minus the area shifted by each of these: about 3 px
# wide, as the owner's mockup.
_ERODE = ((3, 0), (-3, 0), (0, 3), (0, -3), (2, 2), (-2, -2), (2, -2), (-2, 2))
MARGIN_FRACTION = 0.2
# The disc masks kept for reuse (a bit a pixel, so a ring of radius 576, the
# longest at the highest zoom, is 162 KiB): the oldest go over this.
MAX_CACHED_DISC_BYTES = 4 * 1024 * 1024
_SAFE_BORDER = 8  # px inside the cache the view must stay for the edge to be right


def _mask_bytes(mask: pygame.Mask) -> int:
    width, height = mask.get_size()
    return (width * height + 7) // 8


def _ring_mask(radius: int, min_radius: int) -> pygame.Mask:
    """A filled disc of `radius` with a hole of `min_radius` (none when 0)."""
    surf = pygame.Surface((2 * radius + 1, 2 * radius + 1), pygame.SRCALPHA)
    pygame.draw.circle(surf, (255, 255, 255, 255), (radius, radius), radius)
    if min_radius > 0:
        pygame.draw.circle(surf, CLEAR, (radius, radius), min_radius)
    return pygame.mask.from_surface(surf)


class RangeArea:
    """Draws the merged area of the towers' ranges, rebuilding it only when
    it changed. `rebuilds` counts the builds (tests)."""

    def __init__(self) -> None:
        self.rebuilds = 0
        self._key: tuple | None = None
        self._surface: pygame.Surface | None = None
        self._region = pygame.Rect(0, 0, 0, 0)  # in zoomed map pixels
        self._discs: OrderedDict[tuple[int, int], pygame.Mask] = OrderedDict()
        self._disc_bytes = 0

    def draw(self, surface: pygame.Surface, camera, towers) -> None:
        """Draws the area of `towers` (ground towers; anything with
        `position`, `range` and `min_range`) through `camera`, into the
        camera's rect."""
        if not towers:
            return
        view = camera.rect
        scale = camera.scale
        origin = camera.world_to_screen((0, 0))
        # The view in zoomed map pixels: whole pixels, so a pan is a shift.
        # Floored, as Camera.draw() truncates a sprite's center: rounding made
        # the area jump a pixel against the towers while the map scrolls.
        visible = pygame.Rect(
            view.left - math.floor(origin.x),
            view.top - math.floor(origin.y),
            view.w,
            view.h,
        )
        key = (
            scale,
            view.size,
            tuple((t.position.x, t.position.y, t.range, t.min_range) for t in towers),
        )
        if key != self._key or not self._region.inflate(
            -2 * _SAFE_BORDER, -2 * _SAFE_BORDER
        ).contains(visible):
            self._build(key, scale, visible, towers)
        assert self._surface is not None
        surface.blit(
            self._surface,
            view.topleft,
            area=visible.move(-self._region.x, -self._region.y),
            special_flags=ALPHA_BLIT,
        )

    def _disc(self, radius: int, min_radius: int) -> pygame.Mask:
        key = (radius, min_radius)
        disc = self._discs.get(key)
        if disc is None:
            disc = _ring_mask(radius, min_radius)
            self._discs[key] = disc
            self._disc_bytes += _mask_bytes(disc)
            while self._disc_bytes > MAX_CACHED_DISC_BYTES and len(self._discs) > 1:
                _, old = self._discs.popitem(last=False)
                self._disc_bytes -= _mask_bytes(old)
        else:
            self._discs.move_to_end(key)
        return disc

    def _build(self, key: tuple, scale: float, visible: pygame.Rect, towers) -> None:
        margin_x, margin_y = (
            int(visible.w * MARGIN_FRACTION),
            int(visible.h * MARGIN_FRACTION),
        )
        region = visible.inflate(2 * margin_x, 2 * margin_y)
        area = pygame.Mask(region.size)
        for tower in towers:
            radius = int(tower.range * scale)
            if radius <= 0:
                continue
            disc = self._disc(radius, int(tower.min_range * scale))
            cx, cy = round(tower.position.x * scale), round(tower.position.y * scale)
            area.draw(disc, (cx - radius - region.x, cy - radius - region.y))
        inner = area.copy()
        for shift in _ERODE:
            inner = inner.overlap_mask(area, shift)
        edge = area.copy()
        edge.erase(inner, (0, 0))
        surf = self._surface
        if surf is not None and surf.get_size() == region.size:
            surf.fill(CLEAR)  # reused: allocating a new one costs 8 times as much
        else:
            surf = pygame.Surface(region.size, pygame.SRCALPHA)
        area.to_surface(surf, setcolor=TINT, unsetcolor=None)
        edge.to_surface(surf, setcolor=EDGE, unsetcolor=None)
        self._surface, self._region, self._key = surf, region, key
        self.rebuilds += 1
