"""An enemy plane: it flies over the map in a straight line, above the towers and
the other enemies, and doesn't shoot. Each tower type has its own share of damage
against it (`air_share` in config/towers.yaml); one with a share of 0 can't target it
(gameplay.towers.ground_tower), and the air strike's bombs do nothing to it."""

from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2
from pygamine import angle_of_delta

from gameplay.combat.enemy import Enemy
from gameplay.plane_shadow import shadow_center
from gameplay.rotatable_object import cached_rotation, quantise_angle

if TYPE_CHECKING:
    from domain.protocols import IGameContext


class EnemyPlane(Enemy):
    big_death_blast = True
    is_flying = True

    def __init__(
        self,
        enemy_id: int,
        enemy_type: int,
        level: int,
        flight_line: list[Vector2],
        assets,
    ) -> None:
        """`flight_line`: the points it flies through, first to last."""
        self._shadow: pygame.Surface = assets.get_image(f"enemy_{enemy_type}_shadow")
        self.shadow_image = self._shadow  # turned as the plane is
        super().__init__(enemy_id, enemy_type, level, flight_line, assets)

    def _face_toward(self, target: Vector2) -> None:
        """From the cache of turned pictures: all planes on a line share one."""
        delta = target - self.position
        if delta.length_squared() == 0:
            return
        angle = angle_of_delta(delta)
        self.rotate_to_angle_cached(angle)
        self.shadow_image = cached_rotation(self._shadow, quantise_angle(-angle))

    def decrease_hp(
        self, damage: int, ctx: "IGameContext", source=None, hit_from=None
    ) -> None:
        """Takes the share of `damage` that `source`, the tower, does to planes: at
        least 1, or nothing at all, without a flash, with a share of 0."""
        if source is not None:
            if not source.air_share:
                return
            damage = max(1, int(damage * source.air_share))
        super().decrease_hp(damage, ctx, source, hit_from)

    def shadow_screen_center(self, camera) -> tuple[int, int]:
        center = camera.world_to_screen(shadow_center(self.position, self._shadow))
        return int(center.x), int(center.y)

    def draw_shadow(self, surface: pygame.Surface, camera) -> None:
        scaled = camera.scale_image(self.shadow_image)
        surface.blit(scaled, scaled.get_rect(center=self.shadow_screen_center(camera)))
