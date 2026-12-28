"""The game's mouse cursor: a pointer, a hand over things that take a click, a
crosshair while a tower is being placed and a lock over a key that can't be
rebound (Settings > KEYS), all from Kenney's Cursor Pack (CC0).

They are pygamine's hardware cursor states (`Mouse.set_cursors`, its ADR 0011), so
the cursor follows the mouse with no lag. `GameCursor.update()` is the one place that
picks the state, once per frame, from where the mouse is: nothing else switches it.
"""

from __future__ import annotations

from typing import Any, Final

from pygamine import HoverableStateObject, Mouse, Slider
from ui.game_hud import MAXED

POINTER: Final = "pointer"
HAND: Final = "hand"
CROSSHAIR: Final = "crosshair"
LOCK: Final = "lock"

# state -> (image asset key, hotspot in the 32x32 sprite). The hotspot is the pixel a
# click lands on: the arrow's tip, the pointing finger's tip, the crosshair's center,
# the lock's middle.
CURSOR_STATES: Final[dict[str, tuple[str, tuple[int, int]]]] = {
    POINTER: ("cursor_pointer", (4, 2)),
    HAND: ("cursor_hand", (9, 2)),
    CROSSHAIR: ("cursor_crosshair", (15, 15)),
    LOCK: ("cursor_lock", (15, 15)),
}

# Hoverable objects that take no click themselves: icons and captions laid over a button
# (the button under them is the one that counts). Names in config/panels.yaml.
OVERLAYS: Final = frozenset(
    {
        "start_pause_button_icon",
        "upgrade_plane_button_icon",
        "repair_all_button_icon",
        "repair_all_price_text",
        "music_toggle_icon",
        "tower_info_upgrade_icon",
    }
)

# What the tower controller reports under the mouse (`cursor_target`), and what
# Settings does (FIXED_KEY).
BUY_BUTTON: Final = "buy_button"  # a tower's buy button (not a hoverable widget)
PLACE: Final = "place"  # the map, while a tower is being placed
SELECT: Final = "select"  # a tower or plane to select
FIXED_KEY: Final = "fixed_key"  # a gray keycap on Settings > KEYS


def choose_state(*, over_widget: bool, target: str | None) -> str:
    """The cursor state: the hand over a clickable widget or buy button, the
    crosshair where a tower would be placed, the hand over what a click selects,
    the lock over a gray keycap, else the pointer."""
    if target == FIXED_KEY:
        return LOCK
    if over_widget or target in (BUY_BUTTON, SELECT):
        return HAND
    if target == PLACE:
        return CROSSHAIR
    return POINTER


def is_over_widget(
    panel: Any, mouse_pos: tuple[float, float], only: set[int] | None = None
) -> bool:
    """Whether the mouse is on an active, visible button or slider of `panel` that
    a click would act on: not an overlay icon, not a maxed button (the bought plane
    upgrade and a top-level tower's upgrade button ignore clicks). With `only` (ids of objects), nothing else counts: a
    popup blocks what is behind it. A hidden object (a slid-out HUD button, a closed
    tab's row) never is."""
    overlays = {id(panel[name]) for name in OVERLAYS if name in panel}
    for obj in panel.values():
        if not isinstance(obj, (HoverableStateObject, Slider)):
            continue
        if id(obj) in overlays or getattr(obj, "state", None) == MAXED:
            continue
        if only is not None and id(obj) not in only:
            continue
        if obj.active and obj.is_mouse_over(mouse_pos):
            return True
    return False


class GameCursor:
    """Defines the cursor states on a `Mouse` and switches between them."""

    def __init__(self, mouse: Mouse, image_path) -> None:
        """`image_path(key)` resolves a state's image asset key to a file."""
        # Whole-number scaling keeps the pixel art's pixels uniform at any window
        # size. The web keeps pygamine's default (a software cursor there).
        mouse.set_cursors(
            {
                name: (image_path(key), hotspot)
                for name, (key, hotspot) in CURSOR_STATES.items()
            },
            integer_scale=True,
            initial=POINTER,
        )
        self._mouse = mouse

    def update(
        self,
        panel: Any,
        mouse_pos: tuple[float, float],
        target: str | None,
        only: set[int] | None = None,
    ) -> str:
        """Pick this frame's state and apply it; returns the state name."""
        state = choose_state(
            over_widget=is_over_widget(panel, mouse_pos, only),
            target=target,
        )
        self._mouse.set_cursor_state(state)
        return state
