"""The game's keyboard actions and their keys: the one place that lists them.

`KeyBindings` wraps pygamine's `InputMap` (ADR 0003 there) with this game's
actions, their default keys and the rules the Settings > KEYS tab shows. The
hotkeys (`Game`, `TowerPlacementController`), the keyboard camera, the 1-4
badges and the tab all ask this class, so a rebind reaches all of them at once.

Rules kept here, not at the callers:

- One key, one action (`InputMap` enforces it). Esc and F11 are locked actions
  with a row of their own; F1, F2 and Ctrl, Alt and Meta have no row but are
  reserved too. The fixed alternates (the arrows for the camera, the number pad
  for the towers) always work.
- Left and right Shift are one key for the player: every key is normalized with
  `canonical()` before it reaches the map, so a binding on Shift answers to both.
- Which key an action has never changes how it behaves: `_is_plain_press` and
  the other hotkey rules stay with the callers.

`pygame.init()` must have run before a `KeyBindings` is made (the key names).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, Callable

import pygame
from pygamine.util.input_map import InputMap, KeyBindingError


@dataclass(frozen=True)
class KeyAction:
    """One row of the KEYS tab."""

    name: str
    # The rebindable primary key, or None for a locked row (Esc, F11).
    default: int | None
    # Keys that always work and are shown locked beside the primary key (a locked
    # row's own keys when `default` is None).
    fixed_keys: tuple[int, ...] = ()

    @property
    def locked(self) -> bool:
        return self.default is None


MOVE_ACTIONS = ("move_up", "move_down", "move_left", "move_right")
TOWER_ACTIONS = tuple(f"tower_{number}" for number in range(1, 5))

ACTIONS = (
    KeyAction("move_up", pygame.K_w, (pygame.K_UP,)),
    KeyAction("move_down", pygame.K_s, (pygame.K_DOWN,)),
    KeyAction("move_left", pygame.K_a, (pygame.K_LEFT,)),
    KeyAction("move_right", pygame.K_d, (pygame.K_RIGHT,)),
    KeyAction("start_pause", pygame.K_SPACE),
    KeyAction("keep_placing", pygame.K_LSHIFT),
    KeyAction("hide_hud", pygame.K_TAB),
    KeyAction("repair_all", pygame.K_r),
    KeyAction("tower_1", pygame.K_1, (pygame.K_KP1,)),
    KeyAction("tower_2", pygame.K_2, (pygame.K_KP2,)),
    KeyAction("tower_3", pygame.K_3, (pygame.K_KP3,)),
    KeyAction("tower_4", pygame.K_4, (pygame.K_KP4,)),
    KeyAction("upgrade_planes", pygame.K_u),
    KeyAction("upgrade_tower", pygame.K_e),  # a wreck: repair it
    KeyAction("sell_tower", pygame.K_x),
    KeyAction("game_speed", pygame.K_f),  # the HUD's x1 / x2 / x4 button
    KeyAction("pause_after_round", pygame.K_p),  # the HUD's hourglass
    KeyAction("pause_menu", None, (pygame.K_ESCAPE,)),
    KeyAction("fullscreen", None, (pygame.K_F11,)),
)

# The KEYS tab: on the left the camera keys and the tower keys, each as a group
# of keycaps (MOVE_ACTIONS, TOWER_ACTIONS), and under them a row per action on
# towers (TOWER_ROWS: the selected one's and Repair all); on the right one row
# per other action, top to bottom. `ACTIONS` keeps its own order (the saved bindings').
KEY_ROWS = (
    "start_pause",
    "game_speed",
    "pause_after_round",
    "keep_placing",
    "hide_hud",
    "upgrade_planes",
    "pause_menu",
    "fullscreen",
)
TOWER_ROWS = ("upgrade_tower", "sell_tower", "repair_all")

# Reserved with no row: the engine's debug keys, and the modifiers (the hotkeys
# ignore a press with Ctrl, Alt or Meta held, so a key bound to one could never
# work).
_RESERVED = (
    KeyAction("debug_panel", None, (pygame.K_F1,)),
    KeyAction("debug_borders", None, (pygame.K_F2,)),
    KeyAction(
        "modifiers",
        None,
        (
            pygame.K_LCTRL,
            pygame.K_RCTRL,
            pygame.K_LALT,
            pygame.K_RALT,
            pygame.K_LMETA,
            pygame.K_RMETA,
            pygame.K_MODE,  # Alt Gr
        ),
    ),
)

SAVE_KEY = "key_bindings"  # the entry in the settings file

# Actions added after bindings were first saved. A saved entry lacks them and the
# player may already use their default key, which must not cost them their
# bindings: the action then takes the first of _SPARE_KEYS that is free.
_LATER_ACTIONS = (
    "repair_all",
    "upgrade_tower",
    "sell_tower",
    "game_speed",
    "pause_after_round",
)
_SPARE_KEYS = "tyfghvbnqezxcjklmiop"


def is_fixed_action(name: str) -> bool:
    """True for an action whose keys can't be changed (Esc, F11)."""
    return next(action for action in ACTIONS if action.name == name).locked


def canonical(key: int) -> int:
    """`key`, with the right Shift as the left one: the player has one Shift key."""
    return pygame.K_LSHIFT if key == pygame.K_RSHIFT else key


def key_name(key: int) -> str:
    """pygame's name for `key`, or "" if it has none. pygame names no letter
    outside ASCII (ç, ğ, ı, ö, ş, ü, Cyrillic); such a key's code is its Unicode
    letter, and that is its name here: `pygame.key.key_code()` reads it back."""
    name = pygame.key.name(key)
    if not name and 0x80 <= key <= sys.maxunicode and chr(key).isprintable():
        return chr(key)
    return name


class KeyBindings:
    """The actions' keys, with rebinding and saving."""

    def __init__(self) -> None:
        self._map = InputMap()
        for action in (*ACTIONS, *_RESERVED):
            if action.default is None:
                self._map.declare_fixed(action.name, *action.fixed_keys)
            else:
                self._map.declare(action.name, action.default, action.fixed_keys)

    @property
    def input_map(self) -> InputMap:
        """The engine's map underneath, for what takes one (the HUD's tooltips)."""
        return self._map

    # -- asking -----------------------------------------------------------

    def is_action(self, event: pygame.event.Event, name: str) -> bool:
        """True for a KEYDOWN of any key of `name` (either Shift for Shift)."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RSHIFT:
            event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LSHIFT)
        return self._map.is_action(event, name)

    def keys_for(self, name: str) -> tuple[int, ...]:
        """Every key that triggers `name`, for `pygame.key.get_pressed()` checks
        (the right Shift too when the left one is among them)."""
        keys = self._map.keys_for(name)
        if pygame.K_LSHIFT in keys:
            return (*keys, pygame.K_RSHIFT)
        return keys

    def key_for(self, name: str) -> int:
        """The key to show for `name`: its primary key."""
        return self._map.key_for(name)

    def display_keys(self, name: str) -> tuple[tuple[int, bool], ...]:
        """The keys of a row as `(key, locked)`, in the order they are drawn: the
        primary key (not locked) and then the fixed ones (locked)."""
        keys = self._map.keys_for(name)
        if self._map.is_fixed(name):
            return tuple((key, True) for key in keys)
        return ((keys[0], False), *((key, True) for key in keys[1:]))

    def is_locked(self, name: str) -> bool:
        return self._map.is_fixed(name)

    # -- changing ---------------------------------------------------------

    def rebind(self, name: str, key: int) -> str | None:
        """Gives `name` the primary key `key`. Returns None when it is done; if
        another action uses `key` as its primary key, nothing changes and that
        action's name is returned (ask, then `swap`). Raises `KeyBindingError`
        for a reserved key (a locked row's key, a fixed alternate, a modifier,
        F1, F2) or a key with no name."""
        key = canonical(key)
        if self.is_locked(name) or pygame.key.name(key) or not key_name(key):
            return self._map.rebind(name, key)
        # A letter `InputMap.rebind` has no name for (see `key_name`), though its
        # `from_dict` takes it. Never a reserved key: those all have names.
        for other in self._map.rebindable():
            if self._map.key_for(other) == key:
                return None if other == name else other
        self._map.from_dict({**self.to_dict(), name: key_name(key)})
        return None

    def swap(self, a: str, b: str) -> None:
        """Exchanges the keys of two rebindable actions."""
        self._map.swap(a, b)

    def reset(self) -> None:
        """Every action back to its default key."""
        self._map.reset_defaults()

    # -- saving -----------------------------------------------------------

    def to_dict(self) -> dict[str, str]:
        return {
            name: key_name(self._map.key_for(name)) for name in self._map.rebindable()
        }

    def load(self, data: Any) -> bool:
        """Takes the bindings from a settings file's entry. A missing, old or
        hand-edited entry that can't be used (not a dict, an unknown key name,
        one key twice, a reserved key) loads the defaults instead; False then.
        `None` (no entry yet) is the defaults too, and fine. An entry saved
        before an action existed keeps the player's keys (see _LATER_ACTIONS)."""
        if data is None:
            self._map.reset_defaults()
            return True
        try:
            self._map.from_dict(_with_later_actions(_canonical_names(data)))
        except KeyBindingError:
            self._map.reset_defaults()
            return False
        return True

    def on_changed(self, callback: Callable[[], None]) -> None:
        """`callback()` runs after any binding changes."""
        self._map.on_changed(callback)


def _with_later_actions(data: Any) -> Any:
    """`data` with a spare key for each later action it lacks whose default key
    it gives to another action."""
    if not isinstance(data, dict):
        return data
    data = dict(data)
    defaults = {action.name: action.default for action in ACTIONS}
    for name in _LATER_ACTIONS:
        default = defaults[name]
        assert default is not None, f"{name!r} is rebindable"
        used = list(data.values())
        if name in data or key_name(default) not in used:
            continue
        taken = [*used, *(key_name(key) for key in defaults.values() if key)]
        data[name] = next(key for key in _SPARE_KEYS if key not in taken)
    return data


def _canonical_names(data: Any) -> Any:
    """`data` (a saved `to_dict()`), with "right shift" renamed to "left shift".
    Anything that isn't a dict of known key names is passed on as it is for
    `InputMap.from_dict` to refuse."""
    if not isinstance(data, dict):
        return data
    shift = pygame.key.name(pygame.K_LSHIFT)
    right = pygame.key.name(pygame.K_RSHIFT)
    return {
        name: shift if key_name == right else key_name
        for name, key_name in data.items()
    }
