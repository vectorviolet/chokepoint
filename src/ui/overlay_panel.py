"""The game panel's popups: the pause menu, the victory popup and the game over
popup. Each is a group of objects declared in config/panels.yaml (`pause_*`,
`victory_*`, `gameover_*` on the game panel, so they scale with the rest of the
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


# Each popup's buttons, the one focused on opening first.
PAUSE_BUTTONS = ("pause_back", "pause_settings", "pause_music", "pause_main_menu")
VICTORY_BUTTONS = ("victory_continue", "victory_play_again", "victory_main_menu")
GAMEOVER_BUTTONS = ("gameover_play_again", "gameover_main_menu")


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
    ) -> None:
        self._names = tuple(names)
        self._buttons = tuple(buttons)
        self._make_menu = make_menu
        self.menu: ActionMenu | None = None
        # Keys that went down while this popup had the input.
        self._pressed: set[int] = set()
        self.is_open = False
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built game panel, shown or
        hidden as this popup is now."""
        panel = panel_manager["game"]
        self._objects = [panel[name] for name in self._names]
        if self._make_menu is not None:
            focus = None if self.menu is None else self.menu.focused_index()
            self.menu = self._make_menu([panel[name] for name in self._buttons])
            self.menu.focus(focus or 0)
        self._apply()

    def open(self) -> None:
        self._pressed.clear()
        if self.menu is not None:
            self.menu.focus()
        self.is_open = True
        self._apply()

    def close(self) -> None:
        self.is_open = False
        self._apply()

    def handle_event(self, event: pygame.event.Event, mouse_position) -> bool:
        """Moves the focus, and says whether `event` may press a button: the
        release of a key that was already down when the popup opened (Space or
        Enter from the battle) may not, nor may it move the focus."""
        if event.type == pygame.KEYDOWN and not getattr(event, "repeat", False):
            self._pressed.add(event.key)
        elif event.type == pygame.KEYUP:
            if event.key not in self._pressed:
                return False
            self._pressed.discard(event.key)
        if self.menu is not None:
            self.menu.handle_event(event, mouse_position)
        return True

    def _apply(self) -> None:
        for obj in self._objects:
            obj.active = self.is_open  # a no-op when unchanged
