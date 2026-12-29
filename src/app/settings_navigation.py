"""Where up, down, left and right move the keyboard focus on the Settings page.

Every setting is one stop. The DISPLAY, AUDIO, GAME and CONTROLS tabs are a tab
strip and, beside it, one column of rows over Back and Reset; the KEYS tab has
keys side by side, so it moves by position:

    tabs     MOVE CAMERA      W                start / pause
                            A S D              game speed
                                               pause after round
             BUY TOWERS   1 2 3 4              keep placing
                                               hide HUD
                          upgrade / repair     upgrade planes
                          sell tower           (pause menu)
                          repair all           (fullscreen)
    Back                                                   Reset

A table (made from the lists of tabs, stops and keys) says where each stop
leads; a direction it leaves out keeps the focus where it is. Every stop can be
reached from every other. Two things are not moves and are the screen's: right
on a tab button enters that tab, and left and right on a list or slider row
change its value.
"""

from app.key_bindings import (
    KEY_ROWS,
    MOVE_ACTIONS,
    TOWER_ACTIONS,
    TOWER_ROWS,
    is_fixed_action,
)
from app.menu_actions import DOWN, LEFT, RIGHT, UP

Table = dict[str, dict[str, str]]


def _strip(tabs: list[str]) -> Table:
    """The tab buttons: up and down, and down from the last one to Back."""
    table: Table = {}
    for index, name in enumerate(tabs):
        table[name] = {DOWN: tabs[index + 1] if index + 1 < len(tabs) else "back"}
        if index:
            table[name][UP] = tabs[index - 1]
    return table


def column(tabs: list[str], open_tab: str, stops: list[str]) -> Table:
    """A tab whose rows are one column: `stops` from top to bottom, under the
    `open_tab` button."""
    table = _strip(tabs)
    chain = [open_tab, *stops, "back"]
    for above, name, below in zip(chain, chain[1:], chain[2:]):
        table[name] = {UP: above, DOWN: below}
    last = stops[-1] if stops else open_tab
    table["back"] = {UP: last, RIGHT: "reset"}
    table["reset"] = {UP: last, LEFT: "back"}
    return table


def _key(action: str) -> str:
    return f"{action}_key_button"


def keys_table(tabs: list[str], open_tab: str) -> Table:
    """The KEYS tab (`open_tab` is its button)."""
    up, down, left, right = (_key(action) for action in MOVE_ACTIONS)
    one, two, three, four = (_key(action) for action in TOWER_ACTIONS)
    rows = [_key(name) for name in KEY_ROWS if not is_fixed_action(name)]
    upgrade, sell, repair = (_key(name) for name in TOWER_ROWS)
    table: Table = {
        **_strip(tabs),
        up: {UP: open_tab, DOWN: down, LEFT: open_tab, RIGHT: rows[0]},
        left: {UP: up, DOWN: one, LEFT: open_tab, RIGHT: down},
        down: {UP: up, DOWN: two, LEFT: left, RIGHT: right},
        right: {UP: up, DOWN: three, LEFT: down, RIGHT: rows[1]},
        one: {UP: left, DOWN: upgrade, LEFT: open_tab, RIGHT: two},
        two: {UP: down, DOWN: upgrade, LEFT: one, RIGHT: three},
        three: {UP: right, DOWN: upgrade, LEFT: two, RIGHT: four},
        four: {UP: right, DOWN: upgrade, LEFT: three, RIGHT: rows[3]},
        # Right of them is the nearest row that can be rebound.
        upgrade: {UP: one, DOWN: sell, LEFT: open_tab, RIGHT: rows[-1]},
        sell: {UP: upgrade, DOWN: repair, LEFT: open_tab, RIGHT: rows[-1]},
        repair: {UP: sell, DOWN: "back", LEFT: open_tab, RIGHT: rows[-1]},
        "back": {UP: repair, RIGHT: "reset"},
        "reset": {UP: rows[-1], LEFT: "back"},
    }
    # The right column is walked up and down; left goes to what is beside: the
    # camera keys for the first three rows, the tower keys for the next two, and
    # the upgrade row from the last one (level with it).
    for index, name in enumerate(rows):
        table[name] = {
            UP: rows[index - 1] if index else open_tab,
            DOWN: rows[index + 1] if index + 1 < len(rows) else "reset",
            LEFT: right if index < 3 else four if index < 5 else upgrade,
        }
    return table
