"""The selected tower's sell and upgrade buttons (a wreck's: sell and repair,
the wrench in the upgrade button's place): where they are, what they look like
and which one a click lands on. The rules (what an upgrade, a repair or a sale
needs and does) are the tower's: `BaseTower.try_upgrade()`, `try_repair()` and
`sell()`.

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
    REPAIR = "repair"


class TowerActionButtons:
    """Hit areas and drawing of the sell, upgrade and repair buttons of a tower."""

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
        tower without actions (a plane) shows no buttons; a wreck has REPAIR
        where the upgrade button is, at any level; a standing tower at its max
        level has no upgrade hit area."""
        if not tower.has_actions:
            return None
        if self.sell_rect(tower, camera).collidepoint(mouse_pos):
            return ActionButton.SELL
        if not self.upgrade_rect(tower, camera).collidepoint(mouse_pos):
            return None
        if tower.is_destroyed():
            return ActionButton.REPAIR
        return None if tower.is_max_level() else ActionButton.UPGRADE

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
        badge; for a wreck the repair price and the wrench), then the sell price
        and button."""
        if not tower.has_actions:
            return  # no refund or upgrade price on a plane
        screen = camera.world_to_screen(tower.position)

        sell_btn = StateObject(
            None,
            screen + SELL_BTN_OFFSET,
            BTN_SIZE,
            self._assets.image_path("btn_sell"),
        )
        sell_text = self._price_font.render(money(tower.sell_price), True, "white")

        if tower.is_destroyed():
            self._draw_priced(
                surface, screen, game_state, tower.repair_price, "icon_repair"
            )
        elif tower.is_max_level():
            StateObject(
                None,
                screen + MAX_BADGE_OFFSET,
                MAX_BADGE_SIZE,
                self._assets.image_path("btn_max"),
            ).draw(surface)
        else:
            self._draw_priced(
                surface, screen, game_state, tower.upgrade_price, "btn_upgrade"
            )

        surface.blit(sell_text, screen + SELL_TEXT_OFFSET)
        sell_btn.draw(surface)

    def _draw_priced(
        self,
        surface: pygame.Surface,
        screen: Vector2,
        game_state: GameState,
        price: int,
        image_key: str,
    ) -> None:
        """The upgrade button's place: its price (green if affordable, else
        red) and its picture."""
        button = StateObject(
            None,
            screen + UPGRADE_BTN_OFFSET,
            BTN_SIZE,
            self._assets.image_path(image_key),
        )
        color = "green" if game_state.money >= price else "red"
        text = self._price_font.render(money(price), True, color)
        surface.blit(text, screen + UPGRADE_TEXT_OFFSET)
        button.draw(surface)
