"""The game panel's popups: the pause menu, the victory popup and the game over
popup. Each is a group of objects declared in config/panels.yaml (`pause_*`,
`victory_*`, `gameover_*` on the game panel, so they scale with the rest of the
UI) that is shown or hidden together by one `OverlayPanel`; this module only
toggles them. Game handles the buttons and the pausing.

The pause menu isn't part of the HUD slide (Tab), and while any of them is open
its full-screen overlay sits over the HUD.
"""

from collections.abc import Sequence

from pygamine import PanelManager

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


class OverlayPanel:
    """Shows or hides a group of the game panel's objects, by name."""

    def __init__(self, panel_manager: PanelManager, names: Sequence[str]) -> None:
        self._names = tuple(names)
        self.is_open = False
        self.rebind(panel_manager)

    def rebind(self, panel_manager: PanelManager) -> None:
        """Pick up the objects of a freshly (re)built game panel, shown or
        hidden as this popup is now."""
        panel = panel_manager["game"]
        self._objects = [panel[name] for name in self._names]
        self._apply()

    def open(self) -> None:
        self.is_open = True
        self._apply()

    def close(self) -> None:
        self.is_open = False
        self._apply()

    def _apply(self) -> None:
        for obj in self._objects:
            obj.active = self.is_open  # a no-op when unchanged
