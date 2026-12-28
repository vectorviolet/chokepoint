"""Tooltips on the buttons that have a key, those of the control panel and the
tower info panel's two: the button's name and its keycap (ui/keycaps.py, the look of Settings > KEYS), after the pointer has
rested on the button for pygamine's delay (0.4 s).

The tooltip is pygamine's `Tooltip` (its ADR 0004), with three changes: the key
is the game's drawn keycap instead of an icon, it sits beside the button's panel
(left of the control panel, which is at the screen's right edge with its buttons
one below the other; right of the tower info panel, at the left edge), and its
name follows what the button does now (Start or Pause, Upgrade or Repair). A
maxed tower's upgrade button has none.

The tooltips aren't panel objects, so they take no clicks and don't change the
cursor. `Game` runs them: events, one `update()` a frame and `draw()` over the
HUD and under the popups; `hide()` when the HUD takes no hover. The tower buy
buttons have their own tooltip (ui/buy_tooltip.py).
"""

from typing import Any, Callable

import pygame
from pygamine import ALPHA_BLIT, PanelManager
from pygamine.app.mouse import Mouse
from pygamine.ui_widgets.tooltip import Tooltip, TooltipManager

from app.key_bindings import KeyBindings
from app.key_caps import cap_for
from domain.game_state import GameState
from gameplay.towers.base_tower import BaseTower
from ui.keycaps import TOOLTIP_SCALE, KeycapRenderer
from ui.tower_info import SELL_BUTTON, UPGRADE_BUTTON

# The control panel's buttons that have a key, top to bottom.
BUTTONS = (
    "menu_button",
    "start_pause_button",
    "auto_pause_button",
    "keep_placing_button",
    "speed_toggle_button",
    "repair_all_button",
)
# The air strike's round button (ui/skill_bar.py), which is no panel object.
SKILL_BUTTON = "air_strike_button"
# The tower info panel's buttons.
TOWER_BUTTONS = (UPGRADE_BUTTON, SELL_BUTTON)
FONT_SIZE = 30  # like the buy tooltip's name (panels.yaml, tower_info_title)
TEXT_COLOR = (255, 255, 255)
BACKGROUND = (50, 50, 50, 230)
PADDING = 12
GAP = 12  # between the parts, and between the tooltip and the button's panel


def content(button: str, game_state: GameState) -> tuple[str, str | None]:
    """The language key of `button`'s name and the action whose key it shows
    (None: no key), for what the button does now."""
    if button == "menu_button":
        return "settings.key_pause_menu", "pause_menu"
    if button == "start_pause_button":
        name = "hud.pause" if game_state.is_started else "hud.start"
        return name, "start_pause"
    if button == "auto_pause_button":
        return "settings.key_pause_after_round", "pause_after_round"
    if button == "keep_placing_button":
        return "settings.key_keep_placing", "keep_placing"
    if button == "speed_toggle_button":
        return "settings.key_game_speed", "game_speed"
    if button == SKILL_BUTTON:
        return "air_strike.title", "tower_4"  # the skill's key, saved as this
    assert button == "repair_all_button", button
    return "settings.key_repair_all", "repair_all"


def tower_content(button: str, tower: BaseTower | None) -> tuple[str, str] | None:
    """content() for a button of the tower info panel on `tower`'s panel. None:
    no tooltip (the upgrade button of a maxed tower, which does nothing)."""
    if button == SELL_BUTTON:
        return "hud.sell", "sell_tower"
    assert button == UPGRADE_BUTTON, button
    if tower is not None and tower.is_destroyed():
        return "hud.repair", "upgrade_tower"
    if tower is not None and tower.is_max_level():
        return None
    return "hud.upgrade", "upgrade_tower"


class ButtonTooltip(Tooltip):
    """One button's tooltip."""

    def __init__(
        self,
        manager: TooltipManager,
        target: Any,
        bounds: pygame.Rect,
        text_key: str,
        action: str | None,
        *,
        beside: Any,
        keycaps: KeycapRenderer,
        on_right: bool = False,
    ) -> None:
        # Set first: the engine's __init__ already reads the properties below.
        self._beside = beside
        self._keycaps = keycaps
        self._on_right = on_right
        super().__init__(manager, target, bounds, text_key, action)

    @property
    def key_icon(self) -> pygame.Surface | None:
        if self.action is None:
            return None
        key = self.manager.input_map.key_for(self.action)
        return self._keycaps.render(cap_for(key, locked=False))

    @property
    def key_label(self) -> str | None:
        return None  # the keycap is the label

    def set_content(self, text_key: str, action: str | None) -> None:
        """Changes the name and key shown (rendered again only on a change)."""
        if (text_key, action) != (self.text_key, self.action):
            self.text_key, self.action = text_key, action
            self.refresh()

    def _place(self) -> None:
        """Beside the button's panel (left of it, or right with `on_right`),
        level with the button's middle, clamped inside the screen (the engine
        would put it over the next button)."""
        target, panel = self.target.rect, self._beside.rect
        placed = pygame.Rect((0, 0), self.rect.size)
        if self._on_right:
            right_edge = max(target.right, panel.right)
            placed.midleft = (right_edge + self.manager.gap, target.centery)
        else:
            left_edge = min(target.left, panel.left)
            placed.midright = (left_edge - self.manager.gap, target.centery)
        placed.clamp_ip(self.bounds)
        self.rect.topleft = placed.topleft

    def draw(self, surface: pygame.Surface) -> None:
        if not self.shown:
            return
        assert self._surface is not None
        surface.blit(self._surface, self.rect.topleft, special_flags=ALPHA_BLIT)


class HudTooltips:
    """The buttons' tooltips, built anew with each panel rebuild."""

    def __init__(
        self,
        panel_manager: PanelManager,
        canvas: tuple[int, int],
        ui_scale: float,
        *,
        game_state: GameState,
        key_bindings: KeyBindings,
        mouse: Mouse,
        font_path: str,
        selected_tower: Callable[[], BaseTower | None],
        skill_bar: Any,
    ) -> None:
        self._skill_bar = skill_bar
        self._selected_tower = selected_tower
        self._game_state = game_state
        self._key_bindings = key_bindings
        self._mouse = mouse
        self._font_path = font_path
        self.tooltips: dict[str, ButtonTooltip] = {}
        self.rebind(panel_manager, canvas, ui_scale)

    def rebind(
        self, panel_manager: PanelManager, canvas: tuple[int, int], ui_scale: float
    ) -> None:
        """Drops the old tooltips and makes them for a freshly (re)built game
        panel, at `ui_scale` (the HUD's scale)."""
        for tooltip in self.tooltips.values():
            tooltip.on_removed()

        def scaled(value: float) -> int:
            return max(1, round(value * ui_scale))

        manager = TooltipManager(
            self._key_bindings.input_map,
            pygame.font.Font(self._font_path, scaled(FONT_SIZE)),
            mouse=self._mouse,
            text_color=TEXT_COLOR,
            background_color=BACKGROUND,
            border_color=BACKGROUND,
            padding=scaled(PADDING),
            gap=scaled(GAP),
        )
        keycaps = KeycapRenderer(self._font_path, TOOLTIP_SCALE * ui_scale)
        panel = panel_manager["game"]
        bounds = pygame.Rect((0, 0), canvas)
        self.tooltips = {
            name: ButtonTooltip(
                manager,
                panel[name],
                bounds,
                *content(name, self._game_state),
                beside=panel["control_panel_bg"],
                keycaps=keycaps,
            )
            for name in BUTTONS
        }
        self.tooltips[SKILL_BUTTON] = ButtonTooltip(
            manager,
            self._skill_bar.button,
            bounds,
            *content(SKILL_BUTTON, self._game_state),
            beside=self._skill_bar.button,
            keycaps=keycaps,
        )
        for name in TOWER_BUTTONS:
            # Any content does until update() reads the selected tower's.
            start = tower_content(name, None)
            assert start is not None
            self.tooltips[name] = ButtonTooltip(
                manager,
                panel[name],
                bounds,
                *start,
                beside=panel["tower_info_bg"],
                keycaps=keycaps,
                on_right=True,
            )

    @property
    def current(self) -> str | None:
        """The button whose tooltip is visible, if any."""
        return next((name for name, t in self.tooltips.items() if t.shown), None)

    def hide(self) -> None:
        """Hides the visible tooltip and forgets a hover in progress: the next
        one waits the whole delay again."""
        for tooltip in self.tooltips.values():
            tooltip.on_hidden()

    def handle_event(self, event: pygame.event.Event) -> None:
        for tooltip in self.tooltips.values():
            tooltip.handle_event(event, self._mouse.position)

    def update(
        self, *, controls: bool = True, tower_info: bool = True, skill: bool = True
    ) -> None:
        """One frame. A panel that is slid away (its flag False) has none."""
        tower = self._selected_tower()
        new: tuple[str, str | None] | None
        for name, tooltip in self.tooltips.items():
            if name in TOWER_BUTTONS:
                shown, new = tower_info, tower_content(name, tower)
            else:
                shown = skill if name == SKILL_BUTTON else controls
                new = content(name, self._game_state)
            if not shown or new is None:
                tooltip.on_hidden()
                continue
            tooltip.set_content(*new)
            tooltip.update()

    def draw(self, surface: pygame.Surface) -> None:
        for tooltip in self.tooltips.values():
            tooltip.draw(surface)
