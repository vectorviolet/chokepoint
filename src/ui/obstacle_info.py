"""The obstacle panel: a selected map obstacle's name and its Clear button with the
price, at the tower info panel's place, and the outline on its tile.

The button looks and behaves like the tower panel's upgrade button: lighter under
the mouse, gray with a red price while the money is short. What a click does is the
game's (`GameEventsMixin._handle_clear_button`). The objects are declared in
config/panels.yaml (`obstacle_info_*` on the game panel).
"""

from __future__ import annotations

import pygame
from pygamine import ALPHA_BLIT, Camera, PanelManager
from pygamine.util.localization import tr

from domain.game_state import GameState
from gameplay.tilemap import Obstacle
from ui.tower_info import LIT, PRICE_COLOR, SHORT, SHORT_PRICE_COLOR, lighter
from util.text import money

# The "Clear" label on the gray button: white would nearly vanish on it.
SHORT_LABEL_COLOR = (95, 95, 95, 255)
CLEAR_BUTTON = "obstacle_info_clear_button"
OBSTACLE_INFO_OBJECTS = (
    "obstacle_info_bg",
    "obstacle_info_title_text",
    CLEAR_BUTTON,
    "obstacle_info_clear_label",
    "obstacle_info_clear_price",
)

# The outline on the selected obstacle's tile: a soft white line with a faint dark
# one around it, so it reads on the light grass and on the road alike.
OUTLINE_COLOR = (255, 255, 255, 190)
OUTLINE_SHADE = (0, 0, 0, 90)


class ObstacleInfoPanel:
    """Shows the selected obstacle on the game panel's `obstacle_info_*` objects, or
    hides them when none is."""

    def __init__(self, panel_manager: PanelManager, game_state: GameState) -> None:
        """game_state: the money the button's look follows."""
        self._game_state = game_state
        self.obstacle: Obstacle | None = None
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built game panel."""
        panel = panel_manager["game"]
        self._objects = [panel[name] for name in OBSTACLE_INFO_OBJECTS]
        self._title = panel["obstacle_info_title_text"]
        self._button = panel[CLEAR_BUTTON]
        self._price = panel["obstacle_info_clear_price"]
        self._label = panel["obstacle_info_clear_label"]
        self._button.add_surface(LIT, lighter(self._button.images[None]))
        self.show(self.obstacle)

    def show(self, obstacle: Obstacle | None) -> None:
        """Open the panel on `obstacle`, or close it with None. Cheap to call every
        frame: unchanged texts aren't re-rendered."""
        self.obstacle = obstacle
        for obj in self._objects:  # a no-op when unchanged
            obj.active = obstacle is not None
        if obstacle is None:
            # A hidden button gets no mouse motion, so it would come back still lit.
            self._button.clear_hover()
            return
        kind = obstacle.kind
        assert kind is not None  # only a clearable one can be selected
        short = self._game_state.money < kind.price
        state = SHORT if short else (LIT if self._button.hovered else None)
        if self._button.state != state:
            self._button.set_state(state)
        self._title.set_text(tr(f"obstacle.{kind.name}"))
        self._price.set_text(money(kind.price))
        self._price.set_color(SHORT_PRICE_COLOR if short else PRICE_COLOR)
        self._label.set_color(SHORT_LABEL_COLOR if short else PRICE_COLOR)

    def draw_outline(self, surface: pygame.Surface, camera: Camera) -> None:
        """Around the selected obstacle's tiles, over the map."""
        obstacle = self._game_state.selected_obstacle
        if obstacle is None:
            return
        bounds = obstacle.bounds
        top_left = camera.world_to_screen(bounds.topleft)
        bottom_right = camera.world_to_screen(bounds.bottomright)
        size = (
            round(bottom_right.x) - round(top_left.x),
            round(bottom_right.y) - round(top_left.y),
        )
        outline = pygame.Surface(size, pygame.SRCALPHA)
        rect = outline.get_rect()
        pygame.draw.rect(outline, OUTLINE_SHADE, rect, 1, border_radius=6)
        pygame.draw.rect(
            outline, OUTLINE_COLOR, rect.inflate(-2, -2), 2, border_radius=5
        )
        corner = (round(top_left.x), round(top_left.y))
        surface.blit(outline, corner, special_flags=ALPHA_BLIT)
