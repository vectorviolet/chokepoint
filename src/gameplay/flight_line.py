"""The line a run's enemy planes fly (#19): straight across the map, from one edge
to another, any way round and at any place, but never short. One is drawn when a run
starts and the run keeps it (GameState.flight_line, the save's `flight_line`)."""

import logging
import math
import random
from dataclasses import dataclass
from functools import cached_property

from pygame.math import Vector2

from gameplay.strike_route import crossing, direction
from util.constants import TILE_SIZE

logger = logging.getLogger(__name__)

# Lines are drawn in steps of this many degrees, so level and upright ones come up.
ANGLE_STEP_DEG = 5
# More than enough: about five in six draws are long enough on the game's map.
MAX_TRIES = 200
# World px outside the map at which a plane is out of sight whichever way it flies:
# its shadow lies up to 52 px beside it and reaches 37 px further.
OUT_OF_SIGHT = 96
# A saved end may be this far off the map's edge (world px).
EDGE_SLACK = 0.5


@dataclass(frozen=True)
class FlightLine:
    """From `start` to `end`, both on the edge of the map."""

    start: tuple[float, float]
    end: tuple[float, float]
    map_size: tuple[int, int]

    @property
    def points(self) -> list[Vector2]:
        """Its two ends on the map: what the arrows show."""
        return [Vector2(self.start), Vector2(self.end)]

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    @cached_property
    def route(self) -> list[Vector2]:
        """What the planes fly: the line, lengthened at both ends until a plane is
        out of sight, so none appears or vanishes on the map."""
        start, end = self.points
        heading = (end - start).normalize()
        # The same line on the map with a border of OUT_OF_SIGHT around it.
        width, height = (size + 2 * OUT_OF_SIGHT for size in self.map_size)
        span = crossing(
            start + Vector2(OUT_OF_SIGHT, OUT_OF_SIGHT), heading, width, height
        )
        assert span is not None  # its start is inside
        return [start + heading * span[0], start + heading * span[1]]

    def to_save(self) -> list[list[float]]:
        return [list(self.start), list(self.end)]

    @classmethod
    def from_save(cls, saved, map_size: tuple[int, int]) -> "FlightLine | None":
        """The line of a `to_save()` value, or None for anything else: a broken one,
        or one that doesn't go from edge to edge of this map."""
        try:
            (x1, y1), (x2, y2) = saved
        except (TypeError, ValueError):
            return None
        size = max(map_size)
        for value in (x1, y1, x2, y2):
            # Written so that NaN fails it too.
            if type(value) not in (int, float) or not abs(value) <= 2 * size:
                return None
        line = cls((x1, y1), (x2, y2), map_size)
        on_the_edge = all(_is_on_edge(end, map_size) for end in (line.start, line.end))
        return line if on_the_edge and line.length >= TILE_SIZE else None


def _is_on_edge(point: tuple[float, float], map_size: tuple[int, int]) -> bool:
    """Whether `point` is on the map's border."""
    inside = min(
        min(at, size - at) for at, size in zip(point, map_size)
    )  # how far from the nearest side; below 0 off the map
    return abs(inside) <= EDGE_SLACK


def line_through(point: Vector2, angle: float, map_size: tuple[int, int]) -> FlightLine:
    """The line through `point` (on the map) at `angle`, from edge to edge."""
    heading = direction(angle)
    span = crossing(point, heading, *map_size)
    assert span is not None, "the point must be on the map"
    ends = []
    for distance in span:
        end = point + heading * distance
        # Rounding must not put an end off the map.
        x, y = (min(max(v, 0.0), float(size)) for v, size in zip(end, map_size))
        ends.append((x, y))
    return FlightLine(ends[0], ends[1], map_size)


def check_min_length(min_length: float, map_size: tuple[int, int]) -> None:
    """Raises ValueError if no line on the map is that long."""
    longest = math.hypot(*map_size)
    if min_length > longest:
        raise ValueError(
            f"config/waves.yaml: planes: min_line is {min_length}, but the longest "
            f"line across the map is {longest:.0f}"
        )


def random_flight_line(
    rng: random.Random, map_size: tuple[int, int], min_length: float
) -> FlightLine:
    """A random line through a random place on the map, at least `min_length` long.
    The place is a tile or more from the edges, so a level or upright line doesn't
    run along one."""
    check_min_length(min_length, map_size)
    width, height = map_size
    for _ in range(MAX_TRIES):
        angle = rng.randrange(0, 360, ANGLE_STEP_DEG)
        place = Vector2(
            rng.uniform(TILE_SIZE, width - TILE_SIZE),
            rng.uniform(TILE_SIZE, height - TILE_SIZE),
        )
        line = line_through(place, angle, map_size)
        if line.length >= min_length:
            return line
    # Only for a minimum close to the longest there is: corner to corner.
    left, right = (0.0, float(width)) if rng.random() < 0.5 else (float(width), 0.0)
    return FlightLine((left, 0.0), (right, float(height)), map_size)


def line_rng(seed: int) -> random.Random:
    """What the simulator and the play-test save draw a seed's line from: a stream of
    its own, so nothing else that uses the seed changes with it."""
    return random.Random(f"flight line {seed}")
