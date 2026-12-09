"""The selected tower's sell and upgrade buttons: where they are, what they look
like and which one a click lands on. The rules (what an upgrade or a sale needs
and does) are the tower's: `BaseTower.try_upgrade()` and `BaseTower.sell()`.

The buttons hang off the tower in screen space at a fixed size, so they stay the
same size at every zoom."""

from enum import Enum
from typing import TYPE_CHECKING

import pygame
from pygame.math import Vector2

from pygamine import AssetManager, Camera, StateObject
from domain.game_state import GameState
from util.text import money

if TYPE_CHECKING:
    from gameplay.towers import BaseTower

UPGRADE_BTN_OFFSET = Vector2(-55, -105)
SELL_BTN_OFFSET = Vector2(20, -110)
BTN_SIZE = (50, 50)
# The badge shown in the upgrade button's place on a tower at its max level.
MAX_BADGE_OFFSET = Vector2(-60, -85)
MAX_BADGE_SIZE = (50, 25)
UPGRADE_TEXT_OFFSET = Vector2(-50, -60)
SELL_TEXT_OFFSET = Vector2(30, -60)
PRICE_FONT_SIZE = 17


class ActionButton(Enum):
    UPGRADE = "upgrade"
    SELL = "sell"


class TowerActionButtons:
    """Hit areas and drawing of the sell and upgrade buttons of a tower."""

    def __init__(self, assets: AssetManager) -> None:
        self._assets = assets
        self._price_font = pygame.font.Font(
            assets.font_path("fira_sans"), PRICE_FONT_SIZE
        )

    @staticmethod
    def upgrade_rect(tower: "BaseTower", camera: Camera) -> pygame.Rect:
        screen = camera.world_to_screen(tower.position)
        return pygame.Rect(
            screen.x + UPGRADE_BTN_OFFSET.x,
            screen.y + UPGRADE_BTN_OFFSET.y,
            *BTN_SIZE,
        )

    @staticmethod
    def sell_rect(tower: "BaseTower", camera: Camera) -> pygame.Rect:
        screen = camera.world_to_screen(tower.position)
        return pygame.Rect(
            screen.x + SELL_BTN_OFFSET.x,
            screen.y + SELL_BTN_OFFSET.y,
            *BTN_SIZE,
        )

    def button_at(
        self, tower: "BaseTower", mouse_pos: tuple, camera: Camera
    ) -> ActionButton | None:
        """The button of `tower` that `mouse_pos` (screen) is on, or None. A
        tower without actions (a plane, a destroyed one) shows no buttons, and
        one at its max level has no upgrade hit area."""
        if not tower.has_actions:
            return None
        if self.sell_rect(tower, camera).collidepoint(mouse_pos):
            return ActionButton.SELL
        if not tower.is_max_level() and self.upgrade_rect(tower, camera).collidepoint(
            mouse_pos
        ):
            return ActionButton.UPGRADE
        return None

    def hits_button(self, tower: "BaseTower", mouse_pos: tuple, camera: Camera) -> bool:
        return self.button_at(tower, mouse_pos, camera) is not None

    def draw(
        self,
        surface: pygame.Surface,
        tower: "BaseTower",
        game_state: GameState,
        camera: Camera,
    ) -> None:
        """Draws `tower`'s buttons: the upgrade price and button (or the MAX
        badge), then the sell price and button."""
        if not tower.has_actions:
            return  # no refund or upgrade price on a plane or a dead tower
        screen = camera.world_to_screen(tower.position)

        sell_btn = StateObject(
            None,
            screen + SELL_BTN_OFFSET,
            BTN_SIZE,
            self._assets.image_path("btn_sell"),
        )
        sell_text = self._price_font.render(money(tower.sell_price), True, "white")

        if tower.is_max_level():
            StateObject(
                None,
                screen + MAX_BADGE_OFFSET,
                MAX_BADGE_SIZE,
                self._assets.image_path("btn_max"),
            ).draw(surface)
        else:
            upgrade_btn = StateObject(
                None,
                screen + UPGRADE_BTN_OFFSET,
                BTN_SIZE,
                self._assets.image_path("btn_upgrade"),
            )
            upgrade_color = (
                "green" if game_state.money >= tower.upgrade_price else "red"
            )
            upgrade_text = self._price_font.render(
                money(tower.upgrade_price), True, upgrade_color
            )
            surface.blit(upgrade_text, screen + UPGRADE_TEXT_OFFSET)
            upgrade_btn.draw(surface)

        surface.blit(sell_text, screen + SELL_TEXT_OFFSET)
        sell_btn.draw(surface)
