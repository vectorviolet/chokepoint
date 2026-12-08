from pygame.math import Vector2

from gameplay.combat.enemy import Enemy
from gameplay.combat.tank import Tank

TANK_TYPES = (5, 6)


def create_enemy(
    enemy_id: int,
    enemy_type: int,
    level: int,
    waypoints: list[Vector2],
    assets,
) -> Enemy:
    """A new enemy of `enemy_type` at the start of `waypoints`: a Tank for the
    tank types, a plain Enemy for the rest. The one place that chooses the
    class, for the wave manager's spawns and the save's restore."""
    cls = Tank if enemy_type in TANK_TYPES else Enemy
    return cls(enemy_id, enemy_type, level, waypoints, assets)
