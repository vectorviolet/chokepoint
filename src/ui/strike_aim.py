"""What aiming the air strike draws over the map: a band the width the bombs
cover, through the cursor and clipped at the map's edges, with arrows for the
direction of flight and the squadron's silhouettes."""

import pygame
from pygame.math import Vector2
from pygamine import ALPHA_BLIT, AssetManager, Camera

from gameplay.air_strike import AirStrikeControl
from gameplay.rotatable_object import cached_rotation
from gameplay.strike_route import crossing, direction, lane_offsets, side_of
from gameplay.tilemap import Tilemap

FILL = (255, 255, 255, 62)
EDGE_COLOR = (255, 255, 255, 215)
ARROW_COLOR = (255, 255, 255, 190)
ARROW_SPACING = 120  # world px between the arrows along the middle
ARROW_SIZE = 18
PLANES_BEHIND = 330  # world px the silhouettes fly behind the cursor
PLANE_ALPHA = 170
CLEAR = (0, 0, 0, 0)
SLICE = 48  # screen px: the height of the slices the band is cleared and blitted in


def _clipped(points: list, axis: int, limit: float, below: bool) -> list:
    """The polygon `points` cut to one side of `limit` on `axis` (0: x, 1: y)."""
    inside = [(p[axis] <= limit) if below else (p[axis] >= limit) for p in points]
    kept = []
    for i, point in enumerate(points):
        if inside[i] != inside[i - 1]:
            last = points[i - 1]
            t = (limit - last[axis]) / (point[axis] - last[axis])
            kept.append(last.lerp(point, t))
        if inside[i]:
            kept.append(point)
    return kept


def band_slices(points: list, size: tuple[int, int], margin: int) -> list[pygame.Rect]:
    """Rects that cover the polygon `points` (and `margin` px around it) on a
    surface of `size`: one per row of SLICE px, never overlapping. The band is
    a thin part of the canvas at any angle but its bounding box need not be."""
    width, height = size
    rects = []
    for top in range(0, height, SLICE):
        part = _clipped(points, 1, top - margin, False)
        part = _clipped(part, 1, top + SLICE + margin, True)
        if not part:
            continue
        left = max(0, int(min(p.x for p in part)) - margin)
        right = min(width, int(max(p.x for p in part)) + margin + 1)
        if left < right:
            rects.append(pygame.Rect(left, top, right - left, min(SLICE, height - top)))
    return rects


class StrikeAim:
    def __init__(
        self, assets: AssetManager, strike: AirStrikeControl, tilemap: Tilemap
    ) -> None:
        self._assets = assets
        self._strike = strike
        self._map_size = (tilemap.map_width, tilemap.map_height)
        self._band: pygame.Surface | None = None
        self._band_key: tuple | None = None
        self.slices: list[pygame.Rect] = []  # where the band has pixels
        self._shape: tuple | None = None  # all of the key but the position
        self._center = Vector2()  # the cursor the band was drawn through
        self._arrows: list[list[Vector2]] = []
        self._ghosts: dict[tuple, pygame.Surface] = {}
        self.rebuilds = 0  # times the band was drawn anew (tests)

    def map_rect(self, camera: Camera) -> pygame.Rect:
        """The map on screen: what the band is clipped to."""
        left, top = camera.world_to_screen((0, 0))
        right, bottom = camera.world_to_screen(self._map_size)
        return pygame.Rect(
            round(left), round(top), round(right - left), round(bottom - top)
        )

    def corners(self, camera: Camera, target: Vector2) -> list[Vector2]:
        """The band's corners on screen, reaching past the map both ways."""
        heading = direction(self._strike.state.angle)
        side = side_of(heading) * (self._strike.band_width / 2)
        along = heading * sum(self._map_size)
        return [
            camera.world_to_screen(target + along_ + side_)
            for along_, side_ in (
                (-along, -side),
                (along, -side),
                (along, side),
                (-along, side),
            )
        ]

    def draw(self, surface: pygame.Surface, camera: Camera, mouse_pos: tuple) -> None:
        target = camera.screen_to_world(mouse_pos)
        area = surface.get_clip().clip(self.map_rect(camera))
        if not area:
            return
        points = self.corners(camera, target)
        band = self._band_surface(surface.get_size(), camera, target, points)
        parts = [r.clip(area) for r in self.slices]
        surface.blits([(band, r, r, ALPHA_BLIT) for r in parts if r], doreturn=False)
        old_clip = surface.get_clip()
        surface.set_clip(area)
        self._draw_planes(surface, camera, target)
        surface.set_clip(old_clip)

    def _band_surface(self, size, camera, target, points) -> pygame.Surface:
        """The band and its arrows, changed only when they move. A cursor that
        moves repaints no more than the edges' way and the arrows."""
        shape = (size, camera.scale, self._strike.state.angle, self._strike.band_width)
        key = (*shape, *((round(p.x), round(p.y)) for p in points))
        if key == self._band_key and self._band is not None:
            return self._band
        width = max(1, round(camera.scaled(3)))
        center = camera.world_to_screen(target)
        side = side_of(direction(self._strike.state.angle))
        half = camera.scaled(self._strike.band_width / 2)
        arrows = self._arrow_polygons(camera, target)
        shift = (center - self._center).dot(side)
        # Short of the arrows reaching an edge, the old band is mostly the new.
        room = half - camera.scaled(ARROW_SIZE) - 2 * width - 4
        if self._band is not None and shape == self._shape and abs(shift) < room:
            self._move_edges(points, center, side, half, shift, width + 2)
        else:
            self._redraw_fill(size, points)
        band = self._band
        assert band is not None
        pygame.draw.line(band, EDGE_COLOR, points[0], points[1], width)
        pygame.draw.line(band, EDGE_COLOR, points[3], points[2], width)
        for arrow in arrows:
            pygame.draw.polygon(band, ARROW_COLOR, arrow)
        self.slices = band_slices(points, size, width + 2)
        self._shape, self._band_key = shape, key
        self._center, self._arrows = center, arrows
        self.rebuilds += 1
        return band

    def _redraw_fill(self, size, points) -> None:
        if self._band is None or self._band.get_size() != size:
            self._band = pygame.Surface(size, pygame.SRCALPHA)
        else:
            for rect in self.slices:  # only what the last band covered
                self._band.fill(CLEAR, rect)
        pygame.draw.polygon(self._band, FILL, points)

    def _move_edges(self, points, center, side, half, shift, margin) -> None:
        """Takes the band `shift` px sideways: the old arrows are painted over,
        then only the strip each edge went across is cleared and filled."""
        band = self._band
        assert band is not None
        for arrow in self._arrows:
            pygame.draw.polygon(band, FILL, arrow)
        along = (points[1] - points[0]) / 2
        for edge in (-half, half):
            low = edge + min(-shift, 0) - margin
            high = edge + max(-shift, 0) + margin
            for color, first, last in (
                (CLEAR, low, high),
                (FILL, max(low, -half), min(high, half)),
            ):
                pygame.draw.polygon(
                    band,
                    color,
                    [
                        center - along + side * first,
                        center + along + side * first,
                        center + along + side * last,
                        center - along + side * last,
                    ],
                )

    def _arrow_polygons(self, camera, target) -> list[list[Vector2]]:
        """The arrows along the middle, on screen."""
        heading = direction(self._strike.state.angle)
        side = side_of(heading)
        span = crossing(target, heading, *self._map_size)
        if span is None:
            return []
        arrows = []
        first = int(span[0] // ARROW_SPACING)
        for i in range(first, int(span[1] // ARROW_SPACING) + 1):
            if i == 0:
                continue  # the cursor is there
            tip = target + heading * (i * ARROW_SPACING + ARROW_SIZE / 2)
            tail = tip - heading * ARROW_SIZE
            corners = (
                tip,
                tail - side * ARROW_SIZE * 0.7,
                tail + heading * ARROW_SIZE * 0.35,
                tail + side * ARROW_SIZE * 0.7,
            )
            arrows.append([camera.world_to_screen(c) for c in corners])
        return arrows

    def _draw_planes(self, surface, camera, target) -> None:
        """A silhouette in each lane, behind the cursor but on the map."""
        state = self._strike.state
        config = self._strike.config
        heading = direction(state.angle)
        image = self._ghost(camera, state.levels["bombs"] - 1, state.angle)
        for offset in lane_offsets(self._strike.plane_count, config.plane_spacing):
            origin = target + side_of(heading) * offset
            span = crossing(origin, heading, *self._map_size)
            if span is None:
                continue
            along = max(-PLANES_BEHIND, min(0.0, span[0] + 80))
            center = camera.world_to_screen(origin + heading * along)
            surface.blit(image, image.get_rect(center=center))

    def _ghost(self, camera, index: int, angle: int) -> pygame.Surface:
        key = (index, angle, camera.scale)
        image = self._ghosts.get(key)
        if image is None:
            config = self._strike.config
            plane = self._assets.get_image(f"tower_4_lvl{config.sprites[index]}")
            scale = config.scales[index] * camera.scale
            plane = pygame.transform.smoothscale_by(plane, scale)
            image = cached_rotation(plane, -angle).copy()
            image.set_alpha(PLANE_ALPHA)
            if len(self._ghosts) > 64:
                self._ghosts.clear()
            self._ghosts[key] = image
        return image
