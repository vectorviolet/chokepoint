"""What aiming the air strike draws over the map: a band the width the bombs
cover, through the tile under the cursor (marked) and clipped at the map's
edges, with arrows flowing in the direction of flight and the squadron's
silhouettes in formation."""

import pygame
from pygame.math import Vector2
from pygamine import ALPHA_BLIT, AssetManager, Camera

from gameplay.air_strike import AirStrikeControl
from gameplay.rotatable_object import cached_rotation
from gameplay.strike_route import crossing, direction, side_of, tile_center
from gameplay.tilemap import Tilemap
from util.constants import HALF_TILE

FILL = (255, 255, 255, 62)
EDGE_COLOR = (255, 255, 255, 215)
ARROW_COLOR = (255, 255, 255, 190)
ARROW_SPACING = 120  # world px between the arrows along the middle
ARROW_SPEED = 160  # world px per second they move, in real time
ARROW_SIZE = 18
PLANES_BEHIND = 330  # world px the silhouettes fly behind the cursor
PLANE_ALPHA = 170
# The aimed tile: placement's picture of a free tile, in the green of its range
# ring and laid on thicker, so it shows on the white band.
MARK_COLOR = (0, 200, 0)
MARK_LAYERS = 4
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
        self._flow = 0.0  # world px the arrows have moved on, below a spacing
        self._arrow_key: tuple | None = None
        self._arrow_image: pygame.Surface | None = None
        self._ghosts: dict[tuple, pygame.Surface] = {}
        self._mark = assets.get_image("tile_enable").copy()
        self._mark.fill(MARK_COLOR, special_flags=pygame.BLEND_RGB_MULT)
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

    def update(self, frame_ms: float) -> None:
        """Moves the arrows on, in real time."""
        self._flow = (self._flow + frame_ms * ARROW_SPEED / 1000) % ARROW_SPACING

    def draw(self, surface: pygame.Surface, camera: Camera, mouse_pos: tuple) -> None:
        target = tile_center(camera.screen_to_world(mouse_pos), self._map_size)
        area = surface.get_clip().clip(self.map_rect(camera))
        if not area:
            return
        points = self.corners(camera, target)
        band = self._band_surface(surface.get_size(), camera, points)
        parts = [r.clip(area) for r in self.slices]
        surface.blits([(band, r, r, ALPHA_BLIT) for r in parts if r], doreturn=False)
        old_clip = surface.get_clip()
        surface.set_clip(area)
        self._draw_arrows(surface, camera, target)
        self._draw_mark(surface, camera, target)
        self._draw_planes(surface, camera, target)
        surface.set_clip(old_clip)

    def _band_surface(self, size, camera, points) -> pygame.Surface:
        """The band, drawn anew only when it moves: by a tile, a wheel step or
        with the camera."""
        key = (size, camera.scale, *((round(p.x), round(p.y)) for p in points))
        if key == self._band_key and self._band is not None:
            return self._band
        if self._band is None or self._band.get_size() != size:
            self._band = pygame.Surface(size, pygame.SRCALPHA)
        else:
            for rect in self.slices:  # only what the last band covered
                self._band.fill(CLEAR, rect)
        band = self._band
        width = max(1, round(camera.scaled(3)))
        pygame.draw.polygon(band, FILL, points)
        pygame.draw.line(band, EDGE_COLOR, points[0], points[1], width)
        pygame.draw.line(band, EDGE_COLOR, points[3], points[2], width)
        self.slices = band_slices(points, size, width + 2)
        self._band_key = key
        self.rebuilds += 1
        return band

    def _draw_mark(self, surface, camera, target) -> None:
        """The aimed tile, marked as tower placement marks a free tile."""
        corner = camera.world_to_screen(target - Vector2(HALF_TILE, HALF_TILE))
        image = camera.scale_image(self._mark)
        surface.blits([(image, corner, None, ALPHA_BLIT)] * MARK_LAYERS, doreturn=False)

    def arrow_positions(self, target: Vector2) -> list[Vector2]:
        """The arrows' centers (world) on the route through `target`: from its
        start to its end, a little past both so they slide in and out."""
        heading = direction(self._strike.state.angle)
        span = crossing(target, heading, *self._map_size)
        if span is None:
            return []
        first = span[0] - ARROW_SIZE + self._flow
        count = int((span[1] + ARROW_SIZE - first) // ARROW_SPACING) + 1
        return [target + heading * (first + i * ARROW_SPACING) for i in range(count)]

    def _draw_arrows(self, surface, camera, target) -> None:
        image = self._arrow(camera)
        half = Vector2(image.get_size()) / 2
        surface.blits(
            [
                (image, camera.world_to_screen(at) - half, None, ALPHA_BLIT)
                for at in self.arrow_positions(target)
            ],
            doreturn=False,
        )

    def _arrow(self, camera) -> pygame.Surface:
        """One arrow, turned to the route (kept: it only changes with the
        wheel and the zoom)."""
        key = (self._strike.state.angle, camera.scale)
        if key != self._arrow_key or self._arrow_image is None:
            size = camera.scaled(ARROW_SIZE)
            heading = direction(self._strike.state.angle) * size
            side = side_of(heading) * 0.7
            side_px = 2 * int(size) + 4
            image = pygame.Surface((side_px, side_px), pygame.SRCALPHA)
            tip = Vector2(side_px / 2, side_px / 2) + heading / 2
            tail = tip - heading
            corners = [tip, tail - side, tail + heading * 0.35, tail + side]
            pygame.draw.polygon(image, ARROW_COLOR, corners)
            self._arrow_key, self._arrow_image = key, image
        return self._arrow_image

    def _draw_planes(self, surface, camera, target) -> None:
        """The formation's silhouettes, behind the marked tile but, where there
        is room, on the map."""
        state = self._strike.state
        formation = self._strike.formation
        heading = direction(state.angle)
        image = self._ghost(camera, state.levels["bombs"] - 1, state.angle)
        depth = max(back for _, back in formation)
        span = crossing(target, heading, *self._map_size)
        entry = span[0] if span else -PLANES_BEHIND
        lead = max(-PLANES_BEHIND, min(-HALF_TILE * 2, entry + depth + HALF_TILE))
        for side, back in formation:
            at = target + side_of(heading) * side + heading * (lead - back)
            center = camera.world_to_screen(at)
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
