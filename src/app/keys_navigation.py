"""Where the arrows and W/S move the keyboard focus on the Settings > KEYS tab.

The other tabs are one list the focus goes up and down (pygamine's
`MenuController`); this one has keys side by side, so it moves by position:

    tabs     MOVE CAMERA      W                start / pause
                            A S D              keep placing
                                               hide HUD
             BUY TOWERS   1 2 3 4              repair all
                                               upgrade planes
    Back                                                   Reset

A table says where each button leads, by direction; a direction it leaves out
keeps the focus where it is. Every button can be reached from every other.
"""

import pygame

from app.key_bindings import KEY_ROWS, MOVE_ACTIONS, TOWER_ACTIONS, is_fixed_action
from app.settings_tabs import SETTINGS_TABS

_DIRECTIONS = {
    pygame.K_UP: "up",
    pygame.K_w: "up",
    pygame.K_DOWN: "down",
    pygame.K_s: "down",
    pygame.K_LEFT: "left",
    pygame.K_RIGHT: "right",
}


def _key(action: str) -> str:
    return f"{action}_key_button"


def _table() -> dict[str, dict[str, str]]:
    up, down, left, right = (_key(action) for action in MOVE_ACTIONS)
    one, two, three, four = (_key(action) for action in TOWER_ACTIONS)
    rows = [_key(name) for name in KEY_ROWS if not is_fixed_action(name)]
    tabs = [tab.button for tab in SETTINGS_TABS]
    keys_tab = tabs[-1]
    table: dict[str, dict[str, str]] = {
        up: {"up": keys_tab, "down": down, "left": keys_tab, "right": rows[0]},
        left: {"up": up, "down": one, "left": keys_tab, "right": down},
        down: {"up": up, "down": two, "left": left, "right": right},
        right: {"up": up, "down": three, "left": down, "right": rows[1]},
        one: {"up": left, "down": "back", "left": keys_tab, "right": two},
        two: {"up": down, "down": "back", "left": one, "right": three},
        three: {"up": right, "down": "back", "left": two, "right": four},
        four: {"up": right, "down": "back", "left": three, "right": rows[-1]},
        "back": {"up": one, "right": "reset"},
        "reset": {"up": rows[-1], "left": "back"},
    }
    # The right column is walked up and down; left goes to the group beside.
    beside = (right, right, right, four, four)
    for index, (name, neighbor_left) in enumerate(zip(rows, beside, strict=True)):
        table[name] = {
            "up": rows[index - 1] if index else keys_tab,
            "down": rows[index + 1] if index + 1 < len(rows) else "reset",
            "left": neighbor_left,
        }
    # The tab strip: up and down as on every tab (down from the last one into
    # the page), right to what is beside it.
    for index, (name, beside_tab) in enumerate(
        zip(tabs, (up, up, left, left, one), strict=True)
    ):
        table[name] = {
            "down": tabs[index + 1] if index + 1 < len(tabs) else up,
            "right": beside_tab,
        }
        if index:
            table[name]["up"] = tabs[index - 1]
    return table


_TABLE = _table()


def neighbor(button: str, key: int) -> str | None:
    """The button `key` leads to from `button` (names in panels.yaml), or None
    if it doesn't move the focus."""
    direction = _DIRECTIONS.get(key)
    if direction is None:
        return None
    return _TABLE.get(button, {}).get(direction)
