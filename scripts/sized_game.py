"""A Game() whose canvas is exactly the size asked for, for the scripts that
measure or capture it (the benchmarks, scripts/capture_readme.py).

A Game with fresh settings opens fullscreen, where set_resolution() only
remembers the size: headless, the canvas would be the dummy driver's whole
screen (1024x768). And in a window the engine skips a size over 80% of the
screen. So headless a screen with room for `size` is reported while the game is
built. With a real display nothing is faked: `size` is either the screen's own
(fullscreen) or a window that fits it. Either way a different canvas is an
error. Build inside smoke_test.saves_redirected().
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING:
    from app.game import Game


def game_at_size(size: tuple[int, int], **game_args) -> Game:
    from app.game import Game
    from pygamine.app import display

    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        screen = (size[0] * 2, size[1] * 2)
        with patch.object(display, "query_screen_size", lambda: screen):
            game = Game(**game_args)
    else:
        game = Game(**game_args)
    if game.window.get_size() != tuple(size):
        game.set_resolution(size)
        game.set_windowed()
    if game.window.get_size() != tuple(size):
        raise RuntimeError(f"the canvas is {game.window.get_size()}, not {size}")
    return game
