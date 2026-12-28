"""Tank enemy — a heavy walker with an independently rotating muzzle that
fires at the nearest turret. A shell that lands takes its damage off the
turret's HP (`BaseTower.decrease_hp`); a tower whose HP runs out becomes a
wreck, which tanks ignore. Shells still flying at it then are gone: they never
hit a wreck, nor the tower it becomes if repaired.

E5 / E6 share this class; they differ only in the asset key suffix and the
stats loaded from config/enemies.yaml.
"""

from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from gameplay.combat.enemy import Enemy, _BASE_STATS
from gameplay.combat.shots import (
    discard_shot,
    is_out_of_bounds,
    saved_amount,
    saved_number,
    saved_point,
)
from gameplay.combat.targeting import TowerGrid
from gameplay.rotatable_object import (
    RotatableObject,
    cached_rotation,
    quantise_angle,
)
from pygamine import load_image
from pygamine import angle_of_delta, angle_between_points

if TYPE_CHECKING:
    from domain.protocols import IGameContext


# Used when a tank in config/enemies.yaml leaves the key out.
DEFAULT_RANGE = 280
DEFAULT_FIRE_INTERVAL_MS = 2500
DEFAULT_BULLET_DAMAGE = 20


def _given(value: int | None, default: int) -> int:
    return default if value is None else value


def tank_weapon(stats) -> tuple[int, int, int]:
    """(range, fire_interval_ms, bullet_damage) of a tank's `EnemyStats`,
    with the defaults for keys enemies.yaml leaves out (an explicit 0 is
    kept)."""
    return (
        _given(stats.range, DEFAULT_RANGE),
        _given(stats.fire_interval_ms, DEFAULT_FIRE_INTERVAL_MS),
        _given(stats.bullet_damage, DEFAULT_BULLET_DAMAGE),
    )


class Tank(Enemy):
    big_death_blast = True  # a tank explodes bigger than a soldier
    MUZZLE_TIP_FORWARD = 55  # px from tank center to muzzle tip along aim direction

    def __init__(
        self,
        enemy_id: int,
        enemy_type: int,
        level: int,
        waypoints: list[Vector2],
        assets,
    ) -> None:
        super().__init__(enemy_id, enemy_type, level, waypoints, assets)
        self.assets = assets

        stats = _BASE_STATS[enemy_type]
        # None means "not in enemies.yaml"; an explicit 0 is kept.
        self.range, self.fire_interval_ms, self.bullet_damage = tank_weapon(stats)

        muzzle_path = assets.image_path(f"enemy_{enemy_type}_muzzle")
        self._muzzle_base: pygame.Surface = load_image(muzzle_path)
        self._muzzle_image: pygame.Surface = self._muzzle_base
        self._muzzle_angle: float = 0.0

        self.bullets: list = []
        self._last_fire_time: float = 0
        self.now: float = 0  # game time of the latest update_combat()

    # ── combat ───────────────────────────────────────────────────────────────

    def start_reload(self, now: float) -> None:
        """Waits a full fire interval from `now`: a loaded tank, as reload
        times aren't saved."""
        self._last_fire_time = now

    def update_combat(self, ctx: "IGameContext") -> None:
        """Aim muzzle at nearest tower; fire on cooldown when in range."""
        self.now = ctx.time_ms
        nearest, dist_sq = self._nearest_tower(ctx)
        if nearest is None:
            return

        self._aim_at(nearest.position)

        if dist_sq > self.range * self.range:
            return
        if self.now - self._last_fire_time < self.fire_interval_ms:
            return
        self._last_fire_time = self.now
        self._fire(nearest)

    def _fire(self, target_tower) -> None:
        fwd = target_tower.position - self.position
        if fwd.length_squared() == 0:
            return
        tip = self.position + fwd.normalize() * self.MUZZLE_TIP_FORWARD
        self.bullets.append(TankBullet(self, target_tower, tip))
        self.bullets.append(TankMuzzleFlash(self, tip, self._muzzle_angle))

    def _nearest_tower(self, ctx: "IGameContext") -> tuple:
        """(tower, squared distance) of the nearest targetable tower (the
        first in ctx.towers on a tie), at any distance; (None, 0) if none.
        Planes have no HP system, so they're skipped. Uses the context's
        per-tick `tower_grid` if it has one for ctx.towers."""
        grid = ctx.tower_grid
        if grid is None or grid.towers is not ctx.towers:
            grid = TowerGrid(ctx.towers)
        return grid.nearest(self.position)

    def _aim_at(self, target_pos: Vector2) -> None:
        delta = target_pos - self.position
        if delta.length_squared() == 0:
            return
        self._muzzle_angle = angle_of_delta(delta)
        # In ANGLE_STEP steps from the shared rotation cache, like the ground
        # towers' barrels: a tank that keeps turning toward a moving tower
        # no longer rotates a sprite every tick.
        self._muzzle_image = cached_rotation(
            self._muzzle_base, quantise_angle(-self._muzzle_angle)
        )

    # ── rendering hook ───────────────────────────────────────────────────────

    def flash_parts(self) -> list[tuple[pygame.Surface, Vector2]]:
        """A hit flashes the hull and the turret on it, as draw_muzzle()
        draws it."""
        return [*super().flash_parts(), (self._muzzle_image, Vector2(self.position))]

    def draw_muzzle(self, surface: pygame.Surface, camera) -> None:
        scaled = camera.scale_image(self._muzzle_image)
        surface.blit(scaled, scaled.get_rect(center=self.muzzle_screen_center(camera)))

    @property
    def muzzle_image(self) -> pygame.Surface:
        """The turret sprite as drawn, turned toward its aim (unscaled)."""
        return self._muzzle_image

    def muzzle_screen_center(self, camera) -> tuple[int, int]:
        """Where the turret is centered on screen, as draw_muzzle() draws it."""
        center = camera.world_to_screen(self.position)
        return int(center.x), int(center.y)


class TankBullet(RotatableObject):
    """Travels toward a tower and chips at its HP on contact."""

    save_kind = "shell"
    outlives_source = True  # flies on if its tank dies or escapes

    SPEED = 4
    EXPLODE_DISTANCE = 30

    def __init__(
        self, tank: Tank, target_tower, spawn_pos: Vector2 | None = None
    ) -> None:
        spawn = spawn_pos if spawn_pos is not None else tank.position
        super().__init__(tank.assets.image_path("tank_bullet"), spawn)
        self.tank = tank
        self.target_tower = target_tower
        self._target_wrecks = target_tower.times_wrecked
        self.damage = tank.bullet_damage
        self.angle = angle_between_points(self.position, target_tower.position)
        self.rotate_to_angle(self.angle)

    def is_void(self, towers: list) -> bool:
        """Whether it can no longer hit: its target was sold, is a wreck, or
        has been one since the shot (and was repaired). Its next update
        removes it."""
        target = self.target_tower
        return (
            target not in towers
            or target.is_destroyed()
            or target.times_wrecked != self._target_wrecks
        )

    def to_save(self, ctx: "IGameContext") -> dict:
        """What a save file keeps of this shell, which must not be void; who
        fired it is added by the save code (app.shot_save). "target" is the
        tower's place in `ctx.towers`, the order the towers are saved in."""
        return {
            "kind": self.save_kind,
            "damage": self.damage,
            "position": [self.position.x, self.position.y],
            "angle": self.angle,
            "target": ctx.towers.index(self.target_tower),
        }

    def restore(self, saved: dict, ctx: "IGameContext") -> None:
        """Loads the rest of a `to_save()` dict onto a shell built at the
        saved target tower."""
        self.damage = saved_amount(saved["damage"])
        self.position = saved_point(saved["position"])
        self.angle = saved_number(saved["angle"])
        self.rotate_to_angle(self.angle)  # also centers the rect

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, ctx: "IGameContext") -> None:  # type: ignore[override]
        if self.is_void(ctx.towers):
            self._remove()
            return
        if is_out_of_bounds(self.position, ctx):
            self._remove()
            return

        delta = self.target_tower.position - self.position
        if delta.length() <= self.EXPLODE_DISTANCE:
            self.target_tower.decrease_hp(self.damage, ctx, self.position)
            self._remove()
            return

        self.angle = angle_between_points(self.position, self.target_tower.position)
        self.rotate_to_angle(self.angle)
        self.position += delta.normalize() * self.SPEED * ctx.speed
        self.rect.center = self.position

    def _remove(self) -> None:
        discard_shot(self.tank.bullets, self)


class TankMuzzleFlash(RotatableObject):
    """Brief visual flash at the tank's muzzle tip when firing — no damage."""

    FLASH_DURATION_MS = 120

    def __init__(self, tank: Tank, pos: Vector2, angle: float) -> None:
        super().__init__(tank.assets.image_path("tank_muzzle_flash"), pos)
        self.tank = tank
        self.rotate_to_angle(angle)
        self._created_at = tank.now

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, ctx: "IGameContext") -> None:  # type: ignore[override]
        if ctx.time_ms - self._created_at > self.FLASH_DURATION_MS:
            discard_shot(self.tank.bullets, self)
