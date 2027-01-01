from typing import TYPE_CHECKING

from pygame.math import Vector2

from util.config_loader import load_enemy_stats
from gameplay.rotatable_object import RotatableObject

if TYPE_CHECKING:
    from domain.protocols import IGameContext

_BASE_STATS = load_enemy_stats()


class Enemy(RotatableObject):
    """Walks a polyline of world-space waypoints.

    Spawn position is `waypoints[0]`; the enemy advances to each subsequent
    waypoint at `mov_speed * game_speed` pixels per frame, then halts past
    the last vertex (caller checks `reached_end()` to deduct a life).
    """

    # Its death effect (ui.death_feedback): the big blast, or the small one.
    big_death_blast = False
    # Whether it is a plane (gameplay.combat.enemy_plane).
    is_flying = False

    def __init__(
        self,
        enemy_id: int,
        enemy_type: int,
        level: int,
        waypoints: list[Vector2],
        assets,
    ) -> None:
        if not waypoints:
            raise ValueError("Enemy requires at least one waypoint")
        spawn = waypoints[0]
        super().__init__(
            assets.image_path(f"enemy_{enemy_type}"), Vector2(spawn.x, spawn.y)
        )
        self.id = enemy_id
        self.enemy_type = enemy_type
        self.is_walking = True
        self.waypoints = waypoints
        self.waypoint_index = 1  # index of the *next* waypoint to walk to
        self._calculate_stats(enemy_type, level)
        if len(waypoints) > 1:
            self._face_toward(waypoints[1])

    def _calculate_stats(self, enemy_type: int, level: int) -> None:
        stats = _BASE_STATS[enemy_type]
        scale = 1.0 + (level - 1) * 0.25
        self.max_hp = int(stats.hp * scale)
        # The HP bars divide by it. load_enemy_stats rejects an HP below 1
        # and the scale is at least 1 from wave 1 on, so this can't fail.
        assert self.max_hp >= 1, f"enemy type {enemy_type} has max_hp {self.max_hp}"
        self.hp = self.max_hp
        self.kill_money = max(1, int(stats.kill_money * scale))
        self.damage = stats.damage
        self.mov_speed = stats.speed

    def destroy(self, ctx: "IGameContext") -> None:
        if self in ctx.enemies:
            ctx.enemies.remove(self)

    def decrease_hp(
        self, damage: int, ctx: "IGameContext", source=None, hit_from=None
    ) -> None:
        """`source` is the tower whose shot/bomb dealt the damage; it is
        credited with the HP this hit took (overkill not counted) and, if
        this hit kills, with the kill and its money. `hit_from` is where the
        shot or bomb was (world), for the hit's spark; without one the
        spark shows on its center."""
        if self not in ctx.enemies:
            return
        # Cosmetic: the flash and spark.
        ctx.target_hit(self, self.position if hit_from is None else hit_from)
        if source is not None:
            source.record_damage(min(damage, max(0, self.hp)))
        self.hp -= damage
        if self.hp <= 0:
            self.destroy(ctx)
            ctx.enemy_killed(self)
            if source is not None:
                source.record_kill(self.kill_money)

    def reached_end(self) -> bool:
        return self.waypoint_index >= len(self.waypoints)

    def move(self, game_speed: int) -> None:
        if self.reached_end():
            return

        target = self.waypoints[self.waypoint_index]
        step = self.mov_speed * game_speed
        delta = target - self.position

        if delta.length() <= step:
            self.position = Vector2(target)
            self.waypoint_index += 1
            if not self.reached_end():
                self._face_toward(self.waypoints[self.waypoint_index])
        else:
            self.position += delta.normalize() * step

        self.rect.center = self.position

    def to_save(self) -> dict:
        """What a save file keeps of this enemy (one `enemies` entry)."""
        return {
            "id": self.id,
            "enemy_type": self.enemy_type,
            "position": [self.position.x, self.position.y],
            "hp": self.hp,
            "waypoint_index": self.waypoint_index,
        }

    def restore(self, saved: dict) -> None:
        """Loads the rest of a `to_save()` dict onto an enemy built with the
        saved id, type and the run's level: where it is, its HP, and facing its
        next waypoint unless it has reached the end."""
        self.position = Vector2(saved["position"])
        self.waypoint_index = saved["waypoint_index"]
        self.hp = saved["hp"]
        self.rect.center = self.position
        if not self.reached_end():
            self._face_toward(self.waypoints[self.waypoint_index])

    def _face_toward(self, target: Vector2) -> None:
        delta = target - self.position
        self.rotate_to_delta(delta)
