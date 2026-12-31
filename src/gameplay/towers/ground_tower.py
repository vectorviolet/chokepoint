import math
from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from pygamine import angle_of_delta
from gameplay.rotatable_object import RotatableObject, turn_toward, wrap_angle
from domain.game_state import MUZZLE_FLASH_TYPES, GameState, TowerConfig
from gameplay.combat.projectile import MuzzleFlash, Projectile
from gameplay.combat.targeting import EnemyGrid
from gameplay.towers.base_tower import BaseTower
from gameplay.towers.missile_rack import MissileRack
from gameplay.towers.turret_picture import turret_picture
from gameplay.towers.turret_shape import turret_shape
from util.constants import TICK_MS, TILE_SIZE

if TYPE_CHECKING:
    from gameplay.combat.enemy import Enemy
    from pygamine.ui_widgets.menu_controller import SfxPlayer

# How fast the drawn barrel turns toward its target, in degrees per second of
# game time (so pause freezes it and x2/x4 speed it up). A tower fires only once
# its barrel points at the target, so this is gameplay: it decides how long a
# shot at a new target waits (90 degrees in about 0.17 s, half a circle in a
# third of a second). The fastest enemy (speed 1.6 px/tick, 264 px/s) passing a
# tower a tile away sweeps about 240 deg/s, so the barrel keeps up with it.
TURN_RATE_DEG_PER_S = 540

# How far off its target, in degrees, a barrel may point and still fire.
FIRING_TOLERANCE_DEG = 5

# With nothing in range, the barrel follows the nearest enemy up to this many px
# outside it, so the first shot at an arriving enemy rarely has to wait.
AIM_AHEAD_PX = TILE_SIZE

# A tower settles on its target this long before it is loaded (the time half a
# circle takes) and keeps it until the shot. Following the nearest enemy to the
# last moment, one between two lanes would swing from side to side and hardly fire.
SETTLE_MS = 180 / TURN_RATE_DEG_PER_S * 1000


class GroundTower(BaseTower):
    """Stationary tower that aims at the nearest enemy and fires projectiles.

    Covers tower types 1, 2, and 3 — all share the same behavioral contract so
    Liskov substitution holds: a GroundTower can replace any other GroundTower
    without callers noticing.
    """

    def __init__(
        self,
        tower_type: int,
        row: int,
        col: int,
        config: TowerConfig,
        assets,
        audio: "SfxPlayer",
    ) -> None:
        super().__init__(tower_type, row, col, config, assets, audio)
        self.platform = RotatableObject(
            assets.image_path(f"tower_{tower_type}_platform"),
            self.position,
        )
        # The angle the barrel is drawn at (atan2 convention, degrees) and
        # the one it is turning toward: the last target's (or
        # arriving enemy's) direction, None until the tower first aims. Neither
        # is saved: a loaded tower faces its sprite's default way, and turns
        # while it reloads (a load starts the reload anew).
        self.barrel_angle: float = float(self.sprite_orientation)
        self.aim_angle: float | None = None
        # The enemy the next shot is for, once settled on (see SETTLE_MS).
        self._settled_on: Enemy | None = None
        # The (aim, barrel) angles at which the barrel was found resting on its
        # aim: until one changes there is nothing to turn.
        self._rested_at: tuple[float, float] | None = None
        self._rack: MissileRack | None = None  # a missile launcher's
        self._fit_turret()

    def set_level(self, level: int) -> None:
        super().set_level(level)
        self._fit_turret()

    def _fit_turret(self) -> None:
        """The turret of the tower's level, unrotated; a launcher's is full, with
        its first slot next."""
        slots = len(turret_shape(self.tower_type, self.level).slots)
        self._rack = MissileRack(slots) if slots else None
        self._show_turret()

    def _show_turret(self) -> None:
        loaded = None if self._rack is None else self._rack.loaded
        picture = turret_picture(self.assets, self.tower_type, self.level, loaded)
        self.add_surface(self.state, picture)
        self.is_rotated = False
        self.rect.size = picture.get_size()
        self.rect.center = self.position

    def _show_rack(self) -> None:
        """The launcher with the missiles on it now, turned as it was."""
        turned = self.is_rotated
        self._show_turret()
        if turned:
            self.rotate_to_angle_cached(self.barrel_angle)

    def repair(self) -> None:
        """Back as a newly built tower fights: nothing to turn toward, the
        barrel in its default direction and ready to fire."""
        super().repair()  # reloads the sprite, unrotated
        self.barrel_angle = float(self.sprite_orientation)
        self.aim_angle = None
        self._settled_on = None
        self.last_reload_time = 0

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(  # type: ignore[override]
        self, game_state: GameState, enemies: list, enemy_grid: EnemyGrid | None = None
    ) -> None:
        # At most one tick's worth of turning: a tower built mid-run starts
        # with now = 0, and must not snap on its first update.
        # (Compared by hand: min() and max() cost more, on every tower and tick.)
        now = game_state.time_ms
        elapsed_ms = now - self.now
        tick_ms = TICK_MS * game_state.speed
        if elapsed_ms > tick_ms:
            elapsed_ms = tick_ms
        elif elapsed_ms < 0:
            elapsed_ms = 0.0
        self.now = now
        if self.is_destroyed():
            return  # a wreck doesn't aim or fire (its shots in flight fly on)
        rack = self._rack
        if rack is not None and rack.next_fill is not None and now >= rack.next_fill:
            rack.fill(now)
            self._show_rack()
        self._aim_and_fire(enemies, game_state.is_started, enemy_grid, elapsed_ms)

    # Draws through the camera, unlike GameObject.draw() (mypy: override).
    def draw(self, game_state: GameState, camera, surface: pygame.Surface) -> None:  # type: ignore[override]
        """The tower by itself. In a battle ui.tower_painter draws them all."""
        camera.draw(surface, self.platform)
        if self.is_destroyed():
            return  # a wreck: the base alone, with no turret and no range ring

        if game_state.selected_tower is self:
            self.draw_range(surface, camera)

        camera.draw(surface, self)

    def _aim_and_fire(
        self,
        enemies: list,
        is_started: bool,
        enemy_grid: EnemyGrid | None = None,
        elapsed_ms: float = 0.0,
    ) -> None:
        """Aim at the nearest enemy within range and outside the blind spot
        (min_range < distance <= range; the first one in `enemies` on a
        tie) and fire when reloaded and pointing at it. The choice is made
        afresh every tick until SETTLE_MS before the tower is loaded, then kept
        until the shot; an enemy that dies, leaves the range or walks into the
        blind spot is dropped for the next nearest one. `enemy_grid` is this
        tick's grid of `enemies`, shared by all towers; without one, a grid is
        built just for this call.

        With no target, it aims at the nearest enemy that is at most
        AIM_AHEAD_PX out of range, and holds its fire.

        The barrel first turns toward the aim by at most TURN_RATE_DEG_PER_S
        over `elapsed_ms` of game time (it keeps turning toward the last aim
        when no enemy is near). A loaded tower holds its shot until the
        barrel is there."""
        target = None
        if is_started and enemies:
            if enemy_grid is None or enemy_grid.enemies is not enemies:
                enemy_grid = EnemyGrid(enemies)
            target, delta = self._pick_target(enemy_grid)
            if delta is not None and delta.length_squared() != 0:
                self.aim_angle = angle_of_delta(delta)

        self._turn_barrel(elapsed_ms)

        if target is not None and self._is_attack_ready() and self._is_on_target():
            self._shoot(target)

    def flash_parts(self) -> list[tuple[pygame.Surface, Vector2]]:
        """A hit flashes the platform and the turret on it (a wreck has only
        the platform)."""
        if self.is_destroyed():
            return self.platform.flash_parts()
        return self.platform.flash_parts() + super().flash_parts()

    # ── private ───────────────────────────────────────────────────────────────

    def _turn_barrel(self, elapsed_ms: float) -> None:
        aim = self.aim_angle
        if aim is None:
            return
        # A tick in which time passed leaves a resting barrel as it is (a paused
        # one may not: with no step to take, only the exact aim counts as
        # reached). A new sprite (an upgrade, a repair) isn't rotated yet.
        before = self.barrel_angle
        if elapsed_ms > 0 and self.is_rotated and self._rested_at == (aim, before):
            return
        max_step = TURN_RATE_DEG_PER_S * elapsed_ms / 1000
        self.barrel_angle = turn_toward(before, aim, max_step)
        self.rotate_to_angle_cached(self.barrel_angle)  # no-op if the step is unchanged
        rests = elapsed_ms > 0 and self.barrel_angle == before == wrap_angle(aim)
        self._rested_at = (aim, before) if rests else None

    @property
    def has_twin_barrels(self) -> bool:
        """Whether it fires from two barrels: the gun always does, the cannon
        once upgraded to its last level."""
        return turret_shape(self.tower_type, self.level).barrel_spread > 0

    def barrel_direction(self) -> Vector2:
        """The way the barrel is drawn pointing, of length 1."""
        radians = math.radians(self.barrel_angle)
        return Vector2(math.cos(radians), math.sin(radians))

    def barrel_tip(self) -> Vector2:
        """Where the barrel ends as drawn (between the two of a twin one)."""
        tip = turret_shape(self.tower_type, self.level).tip
        return self.position + self.barrel_direction() * tip

    def _is_attack_ready(self) -> bool:
        return self.now - self.last_reload_time > self.speed

    def _pick_target(self, grid: EnemyGrid) -> "tuple[Enemy | None, Vector2 | None]":
        """The enemy to fire at, or None, and the way to aim: at it, or at one
        about to come into range."""
        settled = self._settled_on
        if settled is not None:
            delta = grid.delta_in_range(
                settled, self.position, self.range, self.min_range
            )
            if delta is not None:
                return settled, delta
            self._settled_on = None
        # One lookup for both: the nearest enemy, if in range, is the target.
        nearest, delta = grid.nearest_in_range(
            self.position, self.range + AIM_AHEAD_PX, self.min_range
        )
        if nearest is None or delta.length() > self.range:
            return None, delta
        if self.now - self.last_reload_time > self.speed - SETTLE_MS:
            self._settled_on = nearest
        return nearest, delta

    def _is_on_target(self) -> bool:
        """Whether the barrel points the way the tower aims, near enough to fire
        (with no aim there is nothing to turn to: the enemy is on the tower)."""
        if self.aim_angle is None:
            return True
        off = wrap_angle(self.aim_angle - self.barrel_angle)
        return abs(off) <= FIRING_TOLERANCE_DEG

    def _shoot(self, target) -> None:
        if self.tower_type in MUZZLE_FLASH_TYPES:
            for pos, deals_damage in self._muzzle_positions():
                self.bullets.append(
                    MuzzleFlash(target, self, pos, deals_damage, self.barrel_angle)
                )
        else:
            self._launch_missile(target)
        if self.shoot_sound is not None:
            self.audio.play_sfx(str(self.assets.sound_path(self.shoot_sound)))
        self.last_reload_time = self.now
        self._settled_on = None

    def _launch_missile(self, target) -> None:
        """The missile whose turn it is flies off from its place on the launcher
        as drawn, pointing along the barrel."""
        assert self._rack is not None  # every missile tower has one
        slot = self._rack.launch(self.now, self.speed)
        start = self.slot_position(slot)
        self.bullets.append(
            Projectile(target, self, start=start, angle=self.barrel_angle)
        )
        self._show_rack()

    def is_covering(self, missile: Projectile) -> bool:
        """Whether this launcher, with its missiles underneath, may still cover
        some of `missile` or its flame. Only the place counts, so it holds for a
        missile loaded from a save too."""
        reach = turret_shape(self.tower_type, self.level).covers_within
        if not reach or missile.level != self.level or self.is_destroyed():
            return False
        reach += missile.tail_length
        return self.position.distance_squared_to(missile.position) < reach * reach

    def slot_position(self, slot: int) -> Vector2:
        """The center of the missile in `slot` of a launcher, as drawn."""
        forward, sideways = turret_shape(self.tower_type, self.level).slot(slot)
        along = self.barrel_direction()
        return self.position + along * forward + Vector2(-along.y, along.x) * sideways

    def _muzzle_positions(self) -> list[tuple[Vector2, bool]]:
        """The centers of the muzzle flashes, each starting at its barrel's tip
        as drawn (along barrel_angle, not straight at the target). The first
        deals the damage; the flashes' positions don't affect it."""
        shape = turret_shape(self.tower_type, self.level)
        forward = self.barrel_direction()
        center = self.position + forward * shape.flash_center
        if not self.has_twin_barrels:
            return [(center, True)]
        side = Vector2(-forward.y, forward.x) * shape.barrel_spread
        return [(center + side, True), (center - side, False)]
