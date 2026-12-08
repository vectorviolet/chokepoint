"""What the KEYS tab's keycaps show: one row's keys, from the bindings and the
state of the rebinding (a waiting row shows a prompt in place of its keys)."""

from pygamine.util.localization import tr

from app.key_bindings import KeyBindings
from app.key_names import ARROWS, key_label
from app.key_rebinder import KeyRebinder
from ui.keycaps import NORMAL, REFUSED, WAITING, CapSpec


def cap_for(key: int, locked: bool) -> CapSpec:
    """The keycap of `key`: an arrow for an arrow key, else its name."""
    arrow = ARROWS.get(key)
    return CapSpec(
        text="" if arrow else key_label(key), arrow=arrow, locked=locked, look=NORMAL
    )


def caps_for(
    bindings: KeyBindings, rebinder: KeyRebinder, action: str
) -> list[CapSpec]:
    """The keycaps of the row of `action`, left to right: its key and then the
    fixed ones (locked). While the row waits for a key, one yellow keycap with
    the prompt (red-tinted, saying the key is reserved, after a refused key)."""
    if rebinder.waiting == action:
        if rebinder.reserved:
            return [CapSpec(tr("settings.keys_reserved"), look=REFUSED)]
        return [CapSpec(tr("settings.keys_waiting"), look=WAITING)]
    return [cap_for(key, locked) for key, locked in bindings.display_keys(action)]
