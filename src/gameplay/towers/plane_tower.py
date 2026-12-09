from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from domain.game_state import GameState, TowerConfig
from gameplay.combat.projectile import Bomb
from gameplay.towers.base_tower import BaseTower
from util.constants import MAX_GAME_SPEED

if TYPE_CHECKING:
    from domain.protocols import SfxPlayer

BOMB_DROP_INTERVAL_MS = 500
SHADOW_OFFSET = Vector2(-20, 20)  # world px from the plane's center to its shadow


class PlaneTower(BaseTower):
    draws_own_bullets = True  # bombs fall from under the plane, not over it
    # Flies over the map: selected by a click on its sprite (not its tile),
    # with no sell/upgrade buttons -- planes upgrade together (the plane-upgrade button).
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
        map_width: int,
    ) -> None:
        super().__init__(tower_type, row, col, config, assets, audio)
        self._fit_rect()
        self._map_width = map_width
        self._last_bomb_drop_at: float | None = (
            None  # set on the first update, in game time
        )

    # Takes the battle's state, unlike GameObject.update() (mypy: override).
    def update(self, game_state: GameState, enemies: list, enemy_grid=None) -> None:  # type: ignore[override]
        self.now = game_state.time_ms
        if self._last_bomb_drop_at is None:
            self._last_bomb_drop_at = self.now
        new_level = game_state.plane_level
        if new_level != self.level:
            self.level = new_level
            self.load(
                self.assets.image_path(f"tower_{self.tower_type}_lvl{self.level}")
            )
        if game_state.is_started and not self._is_off_map():
            self.position.x += self.speed * game_state.speed
            self.rect.center = self.position
            self._maybe_drop_bomb()

    def _drop_velocity(self) -> Vector2:
        # Bomb inherits the plane's forward momentum at release; drag in Bomb.update
        # then slows it while the plane keeps cruising, so it lands behind the plane.
        return Vector2(self.speed, 0)

    def _maybe_drop_bomb(self) -> None:
        assert self._last_bomb_drop_at is not None  # set by update()
        if self.now - self._last_bomb_drop_at < BOMB_DROP_INTERVAL_MS:
            return
        if self._bomb_would_land_past_the_edge():
            return  # and none from here on: the plane only flies further
        self._last_bomb_drop_at = self.now
        self.bullets.append(Bomb(self, self._drop_velocity()))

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
        return self.assets.get_image(f"tower_{self.tower_type}_shadow_lvl{self.level}")

    def shadow_screen_pos(self, camera) -> Vector2:
        """The top-left of the shadow as drawn: offset from the plane's center."""
        return camera.world_to_screen(
            (self.position.x + SHADOW_OFFSET.x, self.position.y + SHADOW_OFFSET.y)
        )

    def work(self, enemies: list, is_started: bool, enemy_grid=None) -> None:
        pass  # Planes are purely cosmetic; they do not attack

    def should_remove(self) -> bool:
        return self._is_off_map()

    def load(self, path, size=(0, 0), nine_slice: int = 0) -> None:
        super().load(path, size, nine_slice)
        self._fit_rect()  # the plane upgrade's sprite

    def _fit_rect(self) -> None:
        """Sizes `rect` to the sprite: a plane never rotates, and only
        rotating sizes a RotatableObject's rect."""
        self.rect.size = self.require_image().get_size()  # load() just set it
        self.rect.center = self.position

    def sprite_rect(self) -> pygame.Rect:
        """The plane's sprite in world space, for clicks on it."""
        rect = self.rect.copy()
        rect.center = (round(self.position.x), round(self.position.y))
        return rect

    # No sell or upgrade buttons on a selected plane: it can't be sold, and
    # every plane upgrades at once through the HUD's plane-upgrade button.

    def hits_action_button(self, mouse_pos: tuple, camera) -> bool:
        return False

    def upgrade(self, mouse_pos: tuple, game_state: GameState, camera) -> None:
        pass

    def sell(
        self, mouse_pos: tuple, game_state: GameState, towers: list, camera
    ) -> None:
        pass

    def draw_selected_ui(
        self, surface: pygame.Surface, game_state: GameState, camera
    ) -> None:
        pass

    def get_blocking_position(self) -> tuple | None:
        return None  # Planes fly over the map and never block a build tile

    def _bomb_would_land_past_the_edge(self) -> bool:
        """A bomb dropped now could land past the map's right edge: it drifts
        on with the plane's momentum, at most Bomb.landing_offset at the
        fastest game speed (about 36 px at level 1 and 18 px at level 2), so
        none lands off the map even if the player speeds up mid-fall. The
        plane stops dropping that far before the edge and drops no more while
        its sprite slides off (issue #94, owner's choice)."""
        offset = Bomb.landing_offset(self._drop_velocity(), MAX_GAME_SPEED)
        return self.position.x + offset.x > self._map_width

    def _is_off_map(self) -> bool:
        """Its whole sprite has cleared the map's right edge."""
        return self.position.x - self.rect.width / 2 > self._map_width
