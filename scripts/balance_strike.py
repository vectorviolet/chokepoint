"""How the balance bots aim the air strike: the line that hits the most enemies,
leading them by the time the planes and their bombs take to get there."""

from pygame.math import Vector2

from gameplay.strike_route import (
    direction,
    formation_starts,
    side_of,
    tile_center,
)

# Fire once this many enemies would be hit (or every enemy, if fewer are left).
MIN_TARGETS = 4
# Lines are tried through this many of the enemies, spread along the queue.
AIM_POINTS = 8
ANGLES = range(0, 360, 15)
# x1 ticks from a bomb's drop to its landing, and how far it drifts meanwhile.
FALL_TICKS = 99
BOMB_DRIFT_PX = 33


def position_after(enemy, waypoints: list, ticks: float) -> Vector2:
    """Where `enemy` will be after `ticks` at x1, walking its path."""
    left = enemy.mov_speed * ticks
    here = Vector2(enemy.position)
    for target in waypoints[enemy.waypoint_index :]:
        step = here.distance_to(target)
        if step >= left:
            return here.lerp(target, left / step) if step else here
        left -= step
        here = Vector2(target)
    return here


def hits(strike, enemies: list, waypoints: list, map_size, target: Vector2, angle: int):
    """How many of `enemies` the band of a strike aimed at `target` would cover
    when its bombs get to them."""
    config = strike.config
    heading = direction(angle)
    side = side_of(heading)
    starts = formation_starts(target, angle, strike.formation, map_size, 0)
    start = max(point.dot(heading) for point in starts)  # the front plane
    half = strike.band_width / 2
    count = 0
    for enemy in enemies:
        where = Vector2(enemy.position)
        for _ in range(2):  # the arrival time depends on where it arrives
            along = where.dot(heading) - start
            ticks = max(0, along - BOMB_DRIFT_PX) / config.plane_speed + FALL_TICKS
            where = position_after(enemy, waypoints, ticks)
        if abs((where - target).dot(side)) <= half:
            count += 1
    return count


def best_line(strike, enemies: list, waypoints: list, map_size):
    """(hits, target, angle) of the best line found, or None without enemies. Its
    bombs do nothing to planes, so they don't count."""
    enemies = [enemy for enemy in enemies if not enemy.is_flying]
    if not enemies:
        return None
    step = max(1, len(enemies) // AIM_POINTS)
    best = None
    for enemy in enemies[::step]:
        # Aim where it will be about when the planes are half way across.
        target = tile_center(
            position_after(enemy, waypoints, map_size[0] / 4 + FALL_TICKS), map_size
        )
        for angle in ANGLES:
            count = hits(strike, enemies, waypoints, map_size, target, angle)
            if best is None or count > best[0]:
                best = (count, target, angle)
    return best
