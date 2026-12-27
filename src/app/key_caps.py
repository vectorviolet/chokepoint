"""What the KEYS tab's keycaps show, from the bindings and the state of the
rebinding. A row of the right column shows its keys (a waiting row a prompt in
their place). A key of a group (the camera keys, the tower keys) is too narrow
for the prompt: it turns into a yellow "?" and the prompt is shown beside the
group's title."""

from pygamine.util.localization import tr

from app.key_bindings import MOVE_ACTIONS, TOWER_ACTIONS, KeyBindings
from app.key_names import ARROWS, key_label
from app.key_rebinder import KeyRebinder
from ui.keycaps import NORMAL, REFUSED, WAITING, CapSpec


def cap_for(key: int, locked: bool) -> CapSpec:
    """The keycap of `key`: an arrow for an arrow key, else its name."""
    arrow = ARROWS.get(key)
    return CapSpec(
        text="" if arrow else key_label(key), arrow=arrow, locked=locked, look=NORMAL
    )


# The groups of the KEYS tab, by the name their prompt is asked with.
GROUPS = {"camera_keys": MOVE_ACTIONS, "tower_keys": TOWER_ACTIONS}
WAITING_KEY = "?"


def _prompt(rebinder: KeyRebinder) -> CapSpec:
    if rebinder.reserved:
        return CapSpec(tr("settings.keys_reserved"), look=REFUSED)
    return CapSpec(tr("settings.keys_waiting"), look=WAITING)


def specs_for(
    bindings: KeyBindings, rebinder: KeyRebinder, name: str, part: str = "row"
) -> list[CapSpec]:
    """The keycaps of one `key_caps` object of panels.yaml. `part` is "row" (a
    right column row of `name`), "key" (the group key of action `name`), "fixed"
    (the fixed alternates of `name`, gray), "numpad" (the towers' number pad
    keys as one) or "prompt" (beside the title of group `name`)."""
    if part == "row":
        return caps_for(bindings, rebinder, name)
    if part == "key":
        if rebinder.waiting == name:
            return [CapSpec(WAITING_KEY, look=_prompt(rebinder).look)]
        return [cap_for(bindings.key_for(name), False)]
    if part == "fixed":
        return [
            cap_for(key, True) for key, fixed in bindings.display_keys(name) if fixed
        ]
    if part == "numpad":
        return [CapSpec(tr("keys.num", number="1-4"), locked=True)]
    assert part == "prompt", part
    return [_prompt(rebinder)] if rebinder.waiting in GROUPS[name] else []


def caps_for(
    bindings: KeyBindings, rebinder: KeyRebinder, action: str
) -> list[CapSpec]:
    """The keycaps of the row of `action`, left to right: its key and then the
    fixed ones (locked). While the row waits for a key, one yellow keycap with
    the prompt (red-tinted, saying the key is reserved, after a refused key)."""
    if rebinder.waiting == action:
        return [_prompt(rebinder)]
    return [cap_for(key, locked) for key, locked in bindings.display_keys(action)]
