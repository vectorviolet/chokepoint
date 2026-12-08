"""How a key is named on screen: the KEYS tab's keycaps and the tower bar's badges.

pygame's key names are lower-case English ("space", "left shift", "[1]" for a
number pad digit). The player needs the name in the game's language and in
capitals: the keys that differ from the upper-cased pygame name are in
`config/lang` (`keys.*`), everything else is its pygame name in capitals. The
upper-casing follows the language too (Turkish `i` is `İ`, `ı` is `I`, see
`format.upper_from` in `config/lang`).
"""

import pygame
from pygamine.util.localization import tr

from app.key_bindings import key_name

# Keys whose name is written out in `config/lang`.
_NAMED = {
    pygame.K_SPACE: "keys.space",
    pygame.K_LSHIFT: "keys.shift",
    pygame.K_RSHIFT: "keys.shift",
    pygame.K_RETURN: "keys.enter",
    pygame.K_ESCAPE: "keys.escape",
}

# The arrow keys are drawn as an arrow, not named: the direction by key.
ARROWS = {
    pygame.K_UP: "up",
    pygame.K_DOWN: "down",
    pygame.K_LEFT: "left",
    pygame.K_RIGHT: "right",
}


def _upper(text: str) -> str:
    """`text` in capitals by the current language's rules."""
    table = str.maketrans(tr("format.upper_from"), tr("format.upper_to"))
    return text.translate(table).upper()


def key_label(key: int) -> str:
    """The name of `key` for the player, in capitals, in the current language.
    A key pygame has no name for is "?"."""
    named = _NAMED.get(key)
    if named is not None:
        return tr(named)
    if key == pygame.K_KP_ENTER:  # pygame's "enter"; the main one is "return"
        return tr("keys.num", number=tr("keys.enter"))
    name = key_name(key)
    if not name:
        return "?"
    if name.startswith("[") and name.endswith("]"):  # a number pad key
        return tr("keys.num", number=_upper(name[1:-1]))
    return _upper(name)
