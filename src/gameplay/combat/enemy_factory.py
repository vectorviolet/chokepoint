from pygame.math import Vector2

from domain.game_state import GameState

from gameplay.combat.enemy import _BASE_STATS, Enemy
from gameplay.combat.enemy_plane import EnemyPlane
from gameplay.combat.tank import Tank

TANK_TYPES = (5, 6)


def flies(enemy_type: int) -> bool:
    """Whether `enemy_type` is a plane (`flies` in config/enemies.yaml), which takes
    a flight line instead of the road."""
    return _BASE_STATS[enemy_type].flies


def route_of(
    enemy_type: int, road: list[Vector2], game_state: GameState
) -> list[Vector2]:
    """The points an enemy goes through: the `road`'s, or the run's flight line."""
    if not flies(enemy_type):
        return road
    assert game_state.flight_line is not None, "a run has a line from its start"
    return game_state.flight_line.route


def create_enemy(
    enemy_id: int,
    enemy_type: int,
    level: int,
    waypoints: list[Vector2],
    assets,
) -> Enemy:
    """A new enemy of `enemy_type` at the start of `waypoints` (a flight line for one
    that flies): a Tank for the tank types, an EnemyPlane for those that fly, a
    plain Enemy for the rest. The one place that chooses the class, for the wave
    manager's spawns and the save's restore."""
    cls: type[Enemy]
    if flies(enemy_type):
        cls = EnemyPlane
    else:
        cls = Tank if enemy_type in TANK_TYPES else Enemy
    return cls(enemy_id, enemy_type, level, waypoints, assets)
