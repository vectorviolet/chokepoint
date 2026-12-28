import logging
from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from domain.air_strike import AirStrike, AirStrikeConfig, is_angle
from domain.game_state import GameState, TowerConfig
from gameplay.combat.projectile import Bomb
from gameplay.rotatable_object import cached_rotation
from gameplay.strike_route import direction
from gameplay.towers.base_tower import BaseTower
from util.config_loader import load_air_strike_config
from util.constants import MAX_GAME_SPEED

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from pygamine.ui_widgets.menu_controller import SfxPlayer

BOMB_DROP_INTERVAL_MS = 500
SHADOW_OFFSET = Vector2(-20, 20)  # world px from the plane's center to its shadow
EDGE = 1e-6  # a landing this close past the map's edge counts as on it
_scaled_images: dict[tuple[pygame.Surface, float], pygame.Surface] = {}


class PlaneTower(BaseTower):
    draws_own_bullets = True  # bombs fall from under the plane, not over it
    # Flies over the map: selected by a click on its sprite (not its tile),
    # with no sell/upgrade buttons (`has_actions`) -- planes upgrade together
    # (the air strike's Bombs track).
    is_flying = True
    bomb_interval_ms = BOMB_DROP_INTERVAL_MS

    def __init__(
        self,
        tower_type: int,
        row: int,
        col: int,
        config: TowerConfig,
        assets,
        audio: "SfxPlayer",
        map_size: tuple[float, float],
        strike: AirStrikeConfig | None = None,
    ) -> None:
        """map_size: (width, height) of the map, which the plane crosses in the
        direction `angle` (0, flying right, until `set_angle()`). Give it the
        run's AirStrike as `record` and its kills are credited there too."""
        self.angle = 0.0
        self.heading = Vector2(1, 0)
        self.record: AirStrike | None = None
        self._strike = strike or load_air_strike_config()
        self._map_width, self._map_height = map_size
        self._last_bomb_drop_at: float | None = (
            None  # set on the first update, in game time
        )
        super().__init__(tower_type, row, col, config, assets, audio)
        self._apply_look()

    # ── direction and look ───────────────────────────────────────────────────

    def set_angle(self, angle: float) -> None:
        self.angle = angle % 360
        self.heading = direction(self.angle)
        self._turn_sprite()

    def set_level(self, level: int) -> None:
        self.level = level
        self._apply_look()

    def _apply_look(self) -> None:
        """The level's picture at its size, turned to the direction."""
        index = self.level - 1
        sprite = self._strike.sprites[index]
        scale = self._strike.scales[index]
        key = f"tower_{self.tower_type}_lvl{sprite}"
        self.add_surface(self.state, _scaled(self.assets.get_image(key), scale))
        self._shadow = _scaled(
            self.assets.get_image(f"tower_{self.tower_type}_shadow_lvl{sprite}"), scale
        )
        self._turn_sprite()

    def _turn_sprite(self) -> None:
        """Rotations come from the cache the turrets share. Flying right the
        sprite is the picture itself."""
        source = self._sprite_image()
        self.is_rotated = bool(self.angle)
        self.rotated_image = (
            cached_rotation(source, -round(self.angle)) if self.angle else None
        )
        image = self.image
        assert image is not None
        self.rect.size = image.get_size()
        self.rect.center = self.position

    @property
    def length(self) -> int:
        """Nose to tail, in world px: the unturned picture's width."""
        return self._sprite_image().get_width()

    def place(self, position: Vector2) -> None:
        self.position = Vector2(position)
        self.rect.center = self.position

    # ── flight ────────────────────────────────────────────────────────────────

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, game_state: GameState, enemies: list, enemy_grid=None) -> None:  # type: ignore[override]
        self.now = game_state.time_ms
        if self._last_bomb_drop_at is None:
            self._last_bomb_drop_at = self.now
        new_level = game_state.plane_level
        if new_level != self.level:
            self.set_level(new_level)  # a plane has no HP: only the sprite changes
        if game_state.is_started and not self._has_left():
            self.position += self.heading * (self.speed * game_state.speed)
            self.rect.center = self.position
            self._maybe_drop_bomb()

    def _drop_velocity(self) -> Vector2:
        # Bomb inherits the plane's forward momentum at release; drag in Bomb.update
        # then slows it while the plane keeps cruising, so it lands behind the plane.
        return self.heading * self.speed

    def _maybe_drop_bomb(self) -> None:
        assert self._last_bomb_drop_at is not None  # set by update()
        since = self.now - self._last_bomb_drop_at
        if since < BOMB_DROP_INTERVAL_MS - Bomb.TIME_TOLERANCE_MS:
            return
        if not self._would_land_on_the_map():
            return
        self._last_bomb_drop_at = self.now
        self.bullets.append(Bomb(self, self._drop_velocity()))

    def _would_land_on_the_map(self) -> bool:
        """Whether a bomb dropped now lands on the map at any game speed: it
        drifts on with the plane's momentum, from Bomb.landing_offset at x1 up
        to it at the fastest speed (issue #94, owner's choice)."""
        velocity = self._drop_velocity()
        for speed in (1, MAX_GAME_SPEED):
            landing = self.position + Bomb.landing_offset(velocity, speed)
            if not (
                -EDGE <= landing.x <= self._map_width + EDGE
                and -EDGE <= landing.y <= self._map_height + EDGE
            ):
                return False
        return True

    def _has_left(self) -> bool:
        """Its whole sprite has cleared an edge it is flying away from."""
        half_w, half_h = self.rect.width / 2, self.rect.height / 2
        x, y = self.position
        heading_x, heading_y = self.heading
        return (
            (heading_x > 0 and x - half_w > self._map_width)
            or (heading_x < 0 and x + half_w < 0)
            or (heading_y > 0 and y - half_h > self._map_height)
            or (heading_y < 0 and y + half_h < 0)
        )

    def record_kill(self, money: int) -> None:
        super().record_kill(money)
        if self.record is not None:
            self.record.record_kill(money)

    @property
    def shown_record(self) -> tuple[int, int]:
        """(kills, money earned) for the info panel: the skill's totals."""
        source = self if self.record is None else self.record
        return source.kills, source.money_earned

    # ── saves ────────────────────────────────────────────────────────────────

    def to_save(self) -> dict:
        saved = super().to_save()
        # The levels of the releases with a one-time plane upgrade; the level
        # itself is the air strike's.
        saved["level"] = 2 if self.level >= self.max_level else 1
        if self.angle:  # no key at all flying right, as before there were angles
            saved["angle"] = self.angle
        if self._last_bomb_drop_at is not None:
            saved["since_bomb_ms"] = self.now - self._last_bomb_drop_at
        return saved

    def restore(self, saved: dict) -> None:
        """An old save's plane flies right and times its bombs from its first
        update. A broken angle or time takes that too, with a warning."""
        super().restore(saved)
        angle = saved.get("angle", 0)
        if not is_angle(angle):
            logger.warning("Ignored a broken saved plane angle: %r", angle)
            angle = 0
        self.set_angle(angle)
        self._restored_since_bomb = saved.get("since_bomb_ms")

    def start_reload(self, now: float) -> None:
        """A loaded plane keeps the time since its last bomb, on the new clock."""
        since = getattr(self, "_restored_since_bomb", None)
        if since is None:
            return
        if type(since) not in (int, float) or not 0 <= since <= 1e7:
            logger.warning("Ignored a broken saved bomb time: %r", since)
            return
        self.now = now
        self._last_bomb_drop_at = now - since

    # Draws through the camera, unlike GameObject.draw() (mypy: override).
    def draw(self, game_state: GameState, camera, surface: pygame.Surface) -> None:  # type: ignore[override]
        surface.blit(
            camera.scale_image(self.shadow_image()), self.shadow_screen_pos(camera)
        )

        # Its falling bombs: over the shadow, under the plane.
        for bomb in self.bullets:
            camera.draw(surface, bomb)

        if game_state.selected_tower is self:
            self.draw_range(surface, camera)

        camera.draw(surface, self)

    def shadow_image(self) -> pygame.Surface:
        """The sprite of the shadow drawn under the plane."""
        if not self.angle:
            return self._shadow
        return cached_rotation(self._shadow, -round(self.angle))

    def shadow_screen_pos(self, camera) -> Vector2:
        """The top-left of the shadow as drawn. It is offset from the plane's
        center whichever way it flies, and turns about its own center."""
        grown = Vector2(self.shadow_image().get_size()) - self._shadow.get_size()
        return camera.world_to_screen(self.position + SHADOW_OFFSET - grown / 2)

    def should_remove(self) -> bool:
        return self._has_left()

    def sprite_rect(self) -> pygame.Rect:
        """The plane's sprite in world space, for clicks on it."""
        rect = self.rect.copy()
        rect.center = (round(self.position.x), round(self.position.y))
        return rect

    # Overrides BaseTower's, which answers with the tower's own tile.
    def get_blocking_position(self) -> tuple | None:  # noqa: PLR6301
        return None  # Planes fly over the map and never block a build tile


def _scaled(image: pygame.Surface, scale: float) -> pygame.Surface:
    """`image` at `scale`, one copy per (image, scale): the planes of a level
    share it, and so their rotations in the cache."""
    if scale == 1:
        return image
    key = (image, scale)
    if key not in _scaled_images:
        _scaled_images[key] = pygame.transform.smoothscale_by(image, scale)
    return _scaled_images[key]
