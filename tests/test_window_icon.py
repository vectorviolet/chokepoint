"""The window icon: its file ships and loads, and the game hands it to the engine, which
sets it (and skips a missing file or the web)."""

import pygame

from app.game import WINDOW_ICON, Game
from pygamine import Application


class _Stop(Exception):
    pass


def test_window_icon_is_a_square_image():
    surface = pygame.image.load(WINDOW_ICON)
    assert surface.get_width() == surface.get_height() >= 32


def test_the_game_passes_its_icon_to_the_engine(monkeypatch):
    received = {}

    def stop(self, *args, **kwargs):
        received.update(kwargs)
        raise _Stop

    monkeypatch.setattr(Application, "__init__", stop)
    try:
        Game()
    except _Stop:
        pass
    assert received["window_icon"] == WINDOW_ICON
