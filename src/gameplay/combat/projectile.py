from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from domain.game_state import CANNON_TYPE, MISSILE_TYPE
from gameplay.combat.shots import (
    discard_shot,
    is_out_of_bounds,
    saved_amount,
    saved_number,
    saved_point,
    saved_size,
)
from gameplay.rotatable_object import (
    RotatableObject,
    cut_around_center,
    turn_toward,
)
from util.constants import TICK_MS
from pygamine import angle_between_points

if TYPE_CHECKING:
    from domain.protocols import IGameContext


class LostTarget:
    """What a restored missile flies at when its target had already died or
    escaped as the run was saved: the spot it was left at. It is no enemy
    (no id matches it) and takes no damage, as a dead one doesn't."""

    id = None

    def __init__(self, position: Vector2) -> None:
        self.position = Vector2(position)

    def decrease_hp(self, *args) -> None:
        pass


# (a missile's sprite, its flame's) -> the picture of both and how far behind the
# missile's center the flame ends.
_flaming_missiles: dict[
    tuple[pygame.Surface, pygame.Surface], tuple[pygame.Surface, float]
] = {}


class Projectile(RotatableObject):
    save_kind = "missile"
    outlives_source = True  # flies on if its tower is sold or destroyed
    EXPLODE_DISTANCE = 30
    BULLET_SPEED = 2
    FLAME_SCALE = 0.7  # tower-2 trail flame size relative to the missile sprite
    # How fast the drawn missile turns to the way it flies, in degrees per second
    # of game time: it is launched along the barrel, which may point elsewhere.
    TURN_RATE_DEG_PER_S = 1080

    def __init__(
        self,
        target,
        tower,
        level: int | None = None,
        start: Vector2 | None = None,
        angle: float = 0.0,
    ) -> None:
        """`level`: the tower's level when it fired, if not its level now (a
        restored shot of a tower upgraded since). `start` and `angle`: where the
        missile lay on the launcher and the way it pointed (None: the tower's
        center)."""
        self.level = tower.level if level is None else level
        super().__init__(
            tower.assets.image_path(f"bullet_{tower.tower_type}_lvl{self.level}"),
            tower.position if start is None else start,
        )
        self.angle = angle  # where it is drawn pointing
        self.tower_type = tower.tower_type
        self.target = target
        self.tower = tower
        self.damage = tower.damage
        self._velocity = Vector2(0, 0)
        # For its smoke only (ui.shot_smoke), not saved: how far behind the
        # position the flame ends, and how far the trail has come.
        self.tail_length = 0.0
        self.smoked_to: Vector2 | None = None
        if tower.tower_type == MISSILE_TYPE:
            self._attach_trail_flame(tower)
        self.rotate_to_angle_cached(self.angle)

    def _attach_trail_flame(self, tower) -> None:
        missile = self._sprite_image()
        flame = tower.assets.get_image(f"muzzle_flash_3_lvl{min(self.level, 2)}")
        made = _flaming_missiles.get((missile, flame))
        if made is None:
            made = self._draw_with_flame(missile, flame)
            _flaming_missiles[missile, flame] = made
        picture, self.tail_length = made
        # Registered under the current state (not only shown by the renderer),
        # so a later set_state() can't bring back the bare missile.
        self.add_surface(self.state, picture)
        self.rect.size = picture.get_size()
        self.rect.center = self.position

    @classmethod
    def _draw_with_flame(
        cls, missile: pygame.Surface, flame: pygame.Surface
    ) -> tuple[pygame.Surface, float]:
        flame_w = max(1, int(missile.get_width() * cls.FLAME_SCALE))
        flame_h = max(1, int(missile.get_height() * cls.FLAME_SCALE))
        flame = pygame.transform.smoothscale(flame, (flame_w, flame_h))
        # The flare points backward, away from the missile's nose.
        flame = pygame.transform.rotate(flame, 180)

        # The missile stays in the middle, so that the picture turns around it.
        width = missile.get_width() + 2 * flame_w
        height = max(missile.get_height(), flame_h)
        composite = pygame.Surface((width, height), pygame.SRCALPHA)
        missile_rect = missile.get_rect(center=(width // 2, height // 2))
        # Nudged into the missile from its tail edge, so a small slice is under it.
        flame_rect = flame.get_rect(
            center=(missile_rect.left + int(flame_w * 0.2), height // 2)
        )
        composite.blit(flame, flame_rect)
        composite.blit(missile, missile_rect)
        tail_length = width / 2 - composite.get_bounding_rect().left
        return cut_around_center(composite), tail_length

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, ctx: "IGameContext") -> None:  # type: ignore[override]
        if is_out_of_bounds(self.position, ctx):
            self._remove()
            return

        if not ctx.enemies:
            self._explode(ctx)
            return

        # Re-find target by id in case the list was rebuilt
        for enemy in ctx.enemies:
            if enemy.id == self.target.id:
                self.target = enemy
                break

        # Only the picture turns bit by bit: it flies straight at the target.
        aim = angle_between_points(self.position, self.target.position)
        turn = self.TURN_RATE_DEG_PER_S * TICK_MS / 1000 * ctx.speed
        self.angle = turn_toward(self.angle, aim, turn)
        self.rotate_to_angle_cached(self.angle)

        distance = self.target.position - self.position
        if distance.length() <= self.EXPLODE_DISTANCE:
            self._explode(ctx)
            return

        self._move(distance, ctx.speed)
        ctx.missile_moved(self)  # cosmetic: its smoke trail

    def to_save(self, ctx: "IGameContext") -> dict:
        """What a save file keeps of this missile; who fired it is added by
        the save code (app.shot_save). A target no longer on the map is
        saved as only its last position."""
        alive = any(e.id == self.target.id for e in ctx.enemies)
        return {
            "kind": self.save_kind,
            "level": self.level,
            "damage": self.damage,
            "position": [self.position.x, self.position.y],
            "angle": self.angle,
            "target": self.target.id if alive else None,
            "target_position": [self.target.position.x, self.target.position.y],
        }

    def restore(self, saved: dict, ctx: "IGameContext") -> None:
        """Loads the rest of a `to_save()` dict onto a missile built with the
        saved level and target."""
        self.damage = saved_amount(saved["damage"])
        self.position = saved_point(saved["position"])
        self.angle = saved_number(saved["angle"])
        self.rotate_to_angle_cached(self.angle)
        self.rect.center = self.position

    def _remove(self) -> None:
        discard_shot(self.tower.bullets, self)

    def _explode(self, ctx: "IGameContext") -> None:
        self._remove()
        self.target.decrease_hp(self.damage, ctx, self.tower, self.position)

    def _move(self, distance: Vector2, speed: int) -> None:
        self._velocity = distance.normalize() * self.BULLET_SPEED * speed
        self.position += self._velocity
        self.rect.center = self.position


class MuzzleFlash(RotatableObject):
    """Instant-hit effect for tower types 1 and 3.

    Positioned at the barrel tip (pos). Deals damage on the first update tick
    if deals_damage=True (set False for the second barrel of a twin-gun tower).
    Removes itself after FLASH_DURATION_MS. `angle` is the barrel's drawn
    angle to point the flash along: the flash then stays on the barrel, turning
    with it. None points it at the target, where it stays.
    """

    FLASH_DURATION_MS = 120

    def __init__(
        self,
        target,
        tower,
        pos: Vector2,
        deals_damage: bool = True,
        angle: float | None = None,
    ) -> None:
        super().__init__(
            tower.assets.image_path(
                f"muzzle_flash_{tower.tower_type}_lvl{tower.level}"
            ),
            pos,
        )
        self.tower = tower
        self.target = target
        self.damage = tower.damage
        self._created_at = tower.now
        self._damage_dealt = not deals_damage
        # Its place as seen from the tower with the barrel pointing right.
        self._on_barrel: Vector2 | None = None
        if angle is None:
            angle = angle_between_points(pos, target.position)
        else:
            self._on_barrel = (self.position - tower.position).rotate(-angle)
        self._angle = angle
        self.rotate_to_angle_cached(angle)

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, ctx: "IGameContext") -> None:  # type: ignore[override]
        if not self._damage_dealt:
            for enemy in ctx.enemies:
                if enemy.id == self.target.id:
                    self.target = enemy
                    break
            if self.target in ctx.enemies:
                self.target.decrease_hp(
                    self.damage, ctx, self.tower, self.tower.position
                )
            self._damage_dealt = True
            if self.tower.tower_type == CANNON_TYPE:
                ctx.cannon_fired(self.tower)  # cosmetic: smoke, once per shot

        self._follow_barrel()
        if ctx.time_ms - self._created_at > self.FLASH_DURATION_MS:
            discard_shot(self.tower.bullets, self)

    def _follow_barrel(self) -> None:
        """Stays at the barrel's tip while the turret turns (after its shot it may
        already turn to the next enemy)."""
        if self._on_barrel is None or self.tower.barrel_angle == self._angle:
            return
        self._angle = self.tower.barrel_angle
        self.position = self.tower.position + self._on_barrel.rotate(self._angle)
        self.rotate_to_angle_cached(self._angle)
        self.rect.center = self.position  # moved, even within one rotation step


class Bomb(RotatableObject):
    """Bomb dropped by a plane.

    Released with the plane's forward velocity, then decelerates via drag
    each tick. The plane keeps powering forward at full speed, so the bomb
    visually lags behind it and lands where its momentum runs out. After
    FALL_DURATION_MS of game time it lands: splash damage at once, and the
    context shows the explosion. Damage and radius come from the dropping
    tower's level.
    """

    save_kind = "bomb"
    outlives_source = True  # falls on after its plane leaves the map
    FALL_DURATION_MS = 600
    # Game time is a sum of float ticks: without this the fall would last a
    # tick longer or not depending on the clock's value at the drop, and a
    # bomb restored from a save (another clock) could land a tick off.
    TIME_TOLERANCE_MS = 1e-6
    DRAG = 0.94  # per-tick velocity multiplier at x1 (air resistance)
    SPRITE_SCALE = 0.6  # bullet_2_lvl1 is sized for missiles; scale down for bombs

    def __init__(self, tower, drop_velocity: Vector2) -> None:
        super().__init__(
            tower.assets.image_path("bullet_2_lvl1"),
            tower.position,
        )
        self.tower = tower
        self.damage = tower.damage
        self.radius = tower.range
        self._velocity = Vector2(drop_velocity)
        self._created_at = tower.now
        self._scale_sprite()
        if self._velocity.length_squared() > 0:
            self.rotate_to_delta(self._velocity)

    @classmethod
    def landing_offset(cls, drop_velocity: Vector2, game_speed: float) -> Vector2:
        """The farthest a bomb dropped with `drop_velocity` drifts before it
        lands, while the game speed doesn't exceed `game_speed` (update():
        each tick it moves by velocity * speed, then drag scales the
        velocity by DRAG**speed).

        The geometric series' limit, velocity * speed / (1 - DRAG**speed).
        A fall at exactly `game_speed` comes within 0.1 px of it (the ticks
        after FALL_DURATION_MS would add the rest). Any slower tick, or a
        speed change mid-fall, covers less: speed / (1 - DRAG**speed) grows
        with the speed. So it is an upper bound however game time rounds
        into ticks."""
        assert game_speed > 0  # bombs only fall while the game runs
        return drop_velocity * game_speed / (1 - cls.DRAG**game_speed)

    def _scale_sprite(self) -> None:
        src = self._sprite_image()
        scaled_size = (
            max(1, int(src.get_width() * self.SPRITE_SCALE)),
            max(1, int(src.get_height() * self.SPRITE_SCALE)),
        )
        # Registered under the current state, like the missile's trail flame.
        self.add_surface(self.state, pygame.transform.smoothscale(src, scaled_size))
        self.rect.size = scaled_size
        self.rect.center = self.position

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, ctx: "IGameContext") -> None:  # type: ignore[override]
        elapsed = ctx.time_ms - self._created_at
        if elapsed >= self.FALL_DURATION_MS - self.TIME_TOLERANCE_MS:
            self._detonate(ctx)
            return
        self.position += self._velocity * ctx.speed
        self._velocity *= self.DRAG**ctx.speed  # x2 covers two x1 ticks' worth of drag
        self.rect.center = self.position

    def to_save(self, ctx: "IGameContext") -> dict:
        """What a save file keeps of this falling bomb: how long it has been
        falling, not when it was dropped (game time restarts)."""
        return {
            "kind": self.save_kind,
            "damage": self.damage,
            "radius": self.radius,
            "position": [self.position.x, self.position.y],
            "velocity": [self._velocity.x, self._velocity.y],
            "age_ms": ctx.time_ms - self._created_at,
        }

    def restore(self, saved: dict, ctx: "IGameContext") -> None:
        """Loads the rest of a `to_save()` dict onto a bomb built with the
        saved velocity."""
        self.damage = saved_amount(saved["damage"])
        self.radius = saved_size(saved["radius"])
        self._created_at = ctx.time_ms - saved_size(saved["age_ms"])
        self.position = saved_point(saved["position"])
        self.rect.center = self.position

    def _detonate(self, ctx: "IGameContext") -> None:
        """Lands: damages every enemy within the splash radius once, right
        now (on game time), then tells the context where, for the explosion
        and its sound (cosmetic, on real time: ui.bomb_impact_feedback)."""
        discard_shot(self.tower.bullets, self)
        for enemy in list(ctx.enemies):
            if (enemy.position - self.position).length() <= self.radius:
                enemy.decrease_hp(self.damage, ctx, self.tower, self.position)
        ctx.bomb_landed(Vector2(self.position), self.radius)
