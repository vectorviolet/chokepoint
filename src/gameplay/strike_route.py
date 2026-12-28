"""Where an air strike flies: a straight route through the aimed tile, the
squadron in formation beside and behind it, from one edge of the map to the other. Pure geometry,
shared by the launch, the aiming band and the balance bots."""

from pygame.math import Vector2

from util.constants import TILE_SIZE


def direction(angle: float) -> Vector2:
    """The unit vector of `angle` degrees (0: right; clockwise on screen)."""
    vector = Vector2(1, 0).rotate(angle)
    # Cosines of 90 degrees aren't exactly 0: a straight route stays straight.
    return Vector2(*(0.0 if abs(v) < 1e-9 else v for v in vector))


def side_of(heading: Vector2) -> Vector2:
    return Vector2(-heading.y, heading.x)


def tile_center(point: Vector2, map_size: tuple[int, int]) -> Vector2:
    """The center of the map's tile under `point` (the nearest tile if it is
    off the map): what a strike is aimed at."""
    return Vector2(
        *(
            (min(max(int(at // TILE_SIZE), 0), size // TILE_SIZE - 1) + 0.5) * TILE_SIZE
            for at, size in zip(point, map_size)
        )
    )


def crossing(
    point: Vector2, heading: Vector2, width: float, height: float
) -> tuple[float, float] | None:
    """The (entry, exit) distances along `heading` from `point` at which the
    line through it is on the map, or None if it never is."""
    low, high = -float("inf"), float("inf")
    for start, step, size in (
        (point.x, heading.x, width),
        (point.y, heading.y, height),
    ):
        if step == 0:
            if not 0 <= start <= size:
                return None
            continue
        first, second = sorted((-start / step, (size - start) / step))
        low, high = max(low, first), min(high, second)
    return (low, high) if low <= high else None


def formation_starts(
    target: Vector2,
    angle: float,
    formation: list[tuple[float, float]],
    map_size: tuple[int, int],
    lead: float,
) -> list[Vector2]:
    """Where each plane of a strike aimed at `target` starts, in the
    `formation`'s order ((side, back) per plane): the formation as it is, its
    front `lead` px before the first of its lanes reaches the map."""
    heading = direction(angle)
    origins = [target + side_of(heading) * side for side, _ in formation]
    spans = [crossing(origin, heading, *map_size) for origin in origins]
    entry = min((span[0] for span in spans if span), default=0.0)
    return [
        origin + heading * (entry - lead - back)
        for origin, (_, back) in zip(origins, formation)
    ]
