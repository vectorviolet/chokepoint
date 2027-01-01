"""Before the first round: a group of arrows travels each of the enemies' routes
from its entrance to its exit, waits, and sets out again, so a new player sees
which way the enemies will come. A ring pulses where the group leaves the
entrance and another where it reaches the exit.

It runs on real time (the game is stopped) and is drawn on the ground, under the
towers. Once the first round has started it computes and draws nothing.

The enemy planes' line is shown the same way in red (FLIGHT_COLOR), above the towers
as the planes are, from the wave before the first ones until the first one comes."""

from bisect import bisect_right
from collections.abc import Callable
from itertools import accumulate

import pygame
from pygame.math import Vector2
from pygamine import ALPHA_BLIT, Camera

from gameplay.strike_route import crossing, direction
from ui.arrows import ARROW_COLOR, arrow_image, map_rect

PAUSE_MS = 3000  # between the group leaving the exit and setting out again
SPEED = 700  # world px per second, in real time
COUNT = 8  # arrows in the group
SPACING = 64  # world px from one arrow to the next
SIZE = 28  # world px: an arrow's length
ANGLE_STEP = 5  # degrees: arrows are kept turned in these steps
# A dark line around each, so the white shows on the light ground too.
EDGE_COLOR = (50, 40, 30, 170)
EDGE_WIDTH = 2  # world px
FLIGHT_COLOR = (255, 60, 50, 230)

PULSE_MS = 700  # how long a ring takes to grow and fade
PULSE_STEPS = 14  # pictures of it, each drawn once per zoom
PULSE_RADII = (10, 56)  # world px, as it starts and ends
PULSE_WIDTH = 5  # world px: the white of the ring


def pulse_image(
    step: int, scale: float, color: tuple[int, int, int, int] = ARROW_COLOR
) -> pygame.Surface:
    """The ring `step` of PULSE_STEPS into its pulse, at the zoom `scale`."""
    done = step / PULSE_STEPS
    start, end = PULSE_RADII
    radius = max(1, round((start + (end - start) * done) * scale))
    width = max(1, round(PULSE_WIDTH * scale))
    edge = max(1, round(EDGE_WIDTH * scale))
    side = 2 * (radius + edge) + 2
    image = pygame.Surface((side, side), pygame.SRCALPHA)
    center = (side // 2, side // 2)
    fade = 1 - done
    dark = (*EDGE_COLOR[:3], round(EDGE_COLOR[3] * fade))
    pygame.draw.circle(image, dark, center, radius + edge, width + 2 * edge)
    pygame.draw.circle(image, (*color[:3], round(230 * fade)), center, radius, width)
    return image


class Route:
    """A polyline the enemies walk, measured along its length."""

    def __init__(self, points: list[Vector2], map_size: tuple[int, int]) -> None:
        # A repeated point would make a segment with no direction.
        self.points = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
        assert len(self.points) > 1, "a route needs two different points"
        lengths = (a.distance_to(b) for a, b in zip(self.points, self.points[1:]))
        self._at = list(accumulate(lengths, initial=0.0))  # distance to each point
        self.length = self._at[-1]
        # The distances of the first and last points of it that are on the map:
        # where it comes into sight and leaves it.
        self.first_seen, self.last_seen = self._seen(map_size)

    def _seen(self, map_size: tuple[int, int]) -> tuple[float, float]:
        seen = []
        for start, a, b in zip(self._at, self.points, self.points[1:]):
            length = a.distance_to(b)
            span = crossing(a, (b - a) / length, *map_size)
            if span is None:
                continue
            low, high = max(span[0], 0.0), min(span[1], length)
            if low <= high:
                seen += [start + low, start + high]
        return (min(seen), max(seen)) if seen else (0.0, self.length)

    def point(self, distance: float) -> Vector2:
        """The point `distance` world px from the entrance, held to the ends."""
        distance = min(max(distance, 0.0), self.length)
        i = min(bisect_right(self._at, distance), len(self.points) - 1)
        a, b = self.points[i - 1], self.points[i]
        return a.lerp(b, (distance - self._at[i - 1]) / (self._at[i] - self._at[i - 1]))

    def angle(self, distance: float) -> float:
        """The way an arrow at `distance` points, in degrees (0: right;
        clockwise on screen): from its tail to its tip, so it turns through a
        corner rather than snapping."""
        ahead = self.point(distance + SIZE / 2)
        return Vector2(1, 0).angle_to(ahead - self.point(distance - SIZE / 2))


class PathArrows:
    def __init__(
        self,
        routes: list[list[Vector2]],
        map_size: tuple[int, int],
        showing: Callable[[], bool],
        color: tuple[int, int, int, int] = ARROW_COLOR,
    ) -> None:
        """`routes`: one polyline per route the enemies take (none yet: set_routes()). `showing()` is
        False once there is nothing to show, as after the first round's start."""
        self._color = color
        self._map_size = map_size
        self._showing = showing
        self.set_routes(routes)
        self.clock_ms = 0.0  # into the current cycle
        self.reduce_flashing = False  # no pulses, only the arrows
        self._images: dict[int, pygame.Surface] = {}  # arrows by angle step
        self._pulses: dict[int, pygame.Surface] = {}  # rings by pulse step
        self._scale: float | None = None  # the zoom the images were drawn at

    def set_routes(self, routes: list[list[Vector2]]) -> None:
        self.routes = [Route(points, self._map_size) for points in routes]
        longest = max((route.length for route in self.routes), default=0.0)
        travel = longest + (COUNT - 1) * SPACING
        self.cycle_ms = travel / SPEED * 1000 + PAUSE_MS

    def reset(self) -> None:
        """A run is entered: the group sets out from the entrance."""
        self.clock_ms = 0.0

    def update(self, frame_ms: float) -> None:
        if self._showing():
            self.clock_ms = (self.clock_ms + frame_ms) % self.cycle_ms

    def arrows(self) -> list[tuple[Vector2, float]]:
        """The (world position, angle) of every arrow on the map now."""
        head = self.clock_ms / 1000 * SPEED
        return [
            (route.point(distance), route.angle(distance))
            for route in self.routes
            for distance in (head - i * SPACING for i in range(COUNT))
            if 0 <= distance <= route.length
        ]

    def pulses(self) -> list[tuple[Vector2, int]]:
        """The (world position, step) of every ring growing now: one as the head
        of the group comes into sight and one as it gets to the last point in
        sight. None with Reduce flashing on."""
        if self.reduce_flashing:
            return []
        rings = []
        for route in self.routes:
            for distance in (route.first_seen, route.last_seen):
                age = self.clock_ms - distance / SPEED * 1000
                if 0 <= age < PULSE_MS:
                    step = int(age / PULSE_MS * PULSE_STEPS)
                    rings.append((route.point(distance), step))
        return rings

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if not self._showing():
            return
        if camera.scale != self._scale:
            self._images.clear()
            self._pulses.clear()
            self._scale = camera.scale
        placed = [(self._ring(camera, step), at) for at, step in self.pulses()]
        placed += [(self._arrow(camera, angle), at) for at, angle in self.arrows()]
        old_clip = surface.get_clip()
        surface.set_clip(old_clip.clip(map_rect(camera, self._map_size)))
        for image, at in placed:
            center = camera.world_to_screen(at)
            surface.blit(image, image.get_rect(center=center), special_flags=ALPHA_BLIT)
        surface.set_clip(old_clip)

    def _arrow(self, camera: Camera, angle: float) -> pygame.Surface:
        """The arrow turned to `angle`, kept until the zoom changes."""
        step = round(angle / ANGLE_STEP) % (360 // ANGLE_STEP)
        image = self._images.get(step)
        if image is None:
            heading = direction(step * ANGLE_STEP)
            width = max(1, round(camera.scaled(EDGE_WIDTH)))
            size = camera.scaled(SIZE)
            image = arrow_image(heading, size, EDGE_COLOR, width, self._color)
            self._images[step] = image
        return image

    def _ring(self, camera: Camera, step: int) -> pygame.Surface:
        image = self._pulses.get(step)
        if image is None:
            image = self._pulses[step] = pulse_image(step, camera.scale, self._color)
        return image
