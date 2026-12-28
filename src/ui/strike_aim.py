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


class StrikeAim:
    def __init__(
        self, assets: AssetManager, strike: AirStrikeControl, tilemap: Tilemap
    ) -> None:
        self._assets = assets
        self._strike = strike
        self._map_size = (tilemap.map_width, tilemap.map_height)
        self._band: pygame.Surface | None = None
        self._band_key: tuple | None = None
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
        bounds = band.get_bounding_rect().clip(area) if band else area
        surface.blit(band, bounds, bounds, special_flags=ALPHA_BLIT)
        old_clip = surface.get_clip()
        surface.set_clip(area)
        self._draw_planes(surface, camera, target)
        surface.set_clip(old_clip)

    def _band_surface(self, size, camera, target, points) -> pygame.Surface:
        """The band and its arrows, drawn anew only when they move."""
        key = (size, camera.scale, *((round(p.x), round(p.y)) for p in points))
        if key == self._band_key and self._band is not None:
            return self._band
        if self._band is None or self._band.get_size() != size:
            self._band = pygame.Surface(size, pygame.SRCALPHA)
        band = self._band
        band.fill((0, 0, 0, 0))
        pygame.draw.polygon(band, FILL, points)
        width = max(1, round(camera.scaled(3)))
        pygame.draw.line(band, EDGE_COLOR, points[0], points[1], width)
        pygame.draw.line(band, EDGE_COLOR, points[3], points[2], width)
        self._draw_arrows(band, camera, target)
        self._band_key = key
        self.rebuilds += 1
        return band

    def _draw_arrows(self, band, camera, target) -> None:
        heading = direction(self._strike.state.angle)
        side = side_of(heading)
        span = crossing(target, heading, *self._map_size)
        if span is None:
            return
        first = int(span[0] // ARROW_SPACING)
        for i in range(first, int(span[1] // ARROW_SPACING) + 1):
            if i == 0:
                continue  # the cursor is there
            tip = target + heading * (i * ARROW_SPACING + ARROW_SIZE / 2)
            tail = tip - heading * ARROW_SIZE
            pygame.draw.polygon(
                band,
                ARROW_COLOR,
                [
                    camera.world_to_screen(tip),
                    camera.world_to_screen(tail - side * ARROW_SIZE * 0.7),
                    camera.world_to_screen(tail + heading * ARROW_SIZE * 0.35),
                    camera.world_to_screen(tail + side * ARROW_SIZE * 0.7),
                ],
            )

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
