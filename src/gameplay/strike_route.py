"""Where an air strike flies: a straight route through the aimed point, one lane
per plane of the squadron, from one edge of the map to the other. Pure geometry,
shared by the launch, the aiming band and the balance bots."""

from pygame.math import Vector2


def direction(angle: float) -> Vector2:
    """The unit vector of `angle` degrees (0: right; clockwise on screen)."""
    vector = Vector2(1, 0).rotate(angle)
    # Cosines of 90 degrees aren't exactly 0: a straight route stays straight.
    return Vector2(*(0.0 if abs(v) < 1e-9 else v for v in vector))


def side_of(heading: Vector2) -> Vector2:
    return Vector2(-heading.y, heading.x)


def lane_offsets(planes: int, spacing: float) -> list[float]:
    """How far each plane flies beside the aimed line."""
    return [spacing * (i - (planes - 1) / 2) for i in range(planes)]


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


def lane_starts(
    target: Vector2,
    angle: float,
    planes: int,
    spacing: float,
    map_size: tuple[int, int],
    lead: float,
) -> list[Vector2]:
    """Where each plane of a strike aimed at `target` starts: abreast, `lead`
    px before the first of their lanes reaches the map."""
    heading = direction(angle)
    origins = [
        target + side_of(heading) * offset for offset in lane_offsets(planes, spacing)
    ]
    spans = [crossing(origin, heading, *map_size) for origin in origins]
    entry = min((span[0] for span in spans if span), default=0.0)
    return [origin + heading * (entry - lead) for origin in origins]
