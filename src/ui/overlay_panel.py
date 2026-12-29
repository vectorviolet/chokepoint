"""Popups: the game panel's pause menu, victory popup, game over popup and Sell all question (and,
through `panel=`, the Play page's delete question, app/play_page.py). Each is a group of objects declared in config/panels.yaml (`pause_*`,
`victory_*`, `gameover_*`, `sell_all_*` on the game panel, so they scale with the rest of the
UI) that is shown or hidden together by one `OverlayPanel`; this module only
toggles them and holds the popup's keyboard focus. Game handles the buttons and
the pausing.

The pause menu isn't part of the HUD slide (Tab), and while any of them is open
its full-screen overlay sits over the HUD.
"""

from collections.abc import Callable, Sequence

import pygame
from pygamine import PanelManager

from app.menu_actions import ActionMenu

# The one list of each popup's objects. The panel/GuiObject system has no
# group-visibility concept, so each object's `.active` is set individually.
PAUSE_PANEL_OBJECTS = (
    "pause_overlay",
    "pause_panel_bg",
    "pause_title_text",
    "pause_back",
    "pause_back_text",
    "pause_settings",
    "pause_settings_text",
    "pause_music",
    "pause_music_text",
    "pause_main_menu",
    "pause_main_menu_text",
)

VICTORY_POPUP_OBJECTS = (
    "victory_overlay",
    "victory_panel_bg",
    "victory_title_text",
    "victory_subtitle_text",
    "victory_continue",
    "victory_continue_text",
    "victory_play_again",
    "victory_play_again_text",
    "victory_main_menu",
    "victory_main_menu_text",
)

GAMEOVER_POPUP_OBJECTS = (
    "gameover_overlay",
    "gameover_panel_bg",
    "gameover_title_text",
    "gameover_subtitle_text",
    "gameover_play_again",
    "gameover_play_again_text",
    "gameover_main_menu",
    "gameover_main_menu_text",
)

# The question before the area selection's Sell all (app.area_events).
SELL_ALL_OBJECTS = (
    "sell_all_overlay",
    "sell_all_popup_bg",
    "sell_all_title_text",
    "sell_all_info_text",
    "sell_all_refund_text",
    "sell_all_cancel",
    "sell_all_cancel_text",
    "sell_all_confirm",
    "sell_all_confirm_text",
)

# Each popup's buttons, the one focused on opening first.
PAUSE_BUTTONS = ("pause_back", "pause_settings", "pause_music", "pause_main_menu")
VICTORY_BUTTONS = ("victory_continue", "victory_play_again", "victory_main_menu")
GAMEOVER_BUTTONS = ("gameover_play_again", "gameover_main_menu")
SELL_ALL_BUTTONS = ("sell_all_cancel", "sell_all_confirm")


class OverlayPanel:
    """Shows or hides a group of the game panel's objects, by name. With
    `buttons` (names, the first is focused on opening) and a `make_menu`, the
    popup has keyboard focus (`handle_event`)."""

    def __init__(
        self,
        panel_manager: PanelManager,
        names: Sequence[str],
        buttons: Sequence[str] = (),
        make_menu: Callable[[list], ActionMenu] | None = None,
        panel: str = "game",
    ) -> None:
        self._panel = panel
        self._names = tuple(names)
        self._buttons = tuple(buttons)
        self._make_menu = make_menu
        self.menu: ActionMenu | None = None
        self.is_open = False
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built panel, shown or
        hidden as this popup is now."""
        panel = panel_manager[self._panel]
        self._objects = [panel[name] for name in self._names]
        if self._make_menu is not None:
            focus = None if self.menu is None else self.menu.focused_index()
            self.menu = self._make_menu([panel[name] for name in self._buttons])
            self.menu.focus(focus or 0)
        self._apply()

    def open(self) -> None:
        if self.menu is not None:
            self.menu.focus()
        self.is_open = True
        self._apply()

    def close(self) -> None:
        self.is_open = False
        self._apply()

    def handle_event(self, event: pygame.event.Event, mouse_position) -> None:
        """Moves the popup's focus (a key held since before it opened never
        gets here, see `Game._is_stale_release`)."""
        if self.menu is not None:
            self.menu.handle_event(event, mouse_position)

    def _apply(self) -> None:
        for obj in self._objects:
            obj.active = self.is_open  # a no-op when unchanged
