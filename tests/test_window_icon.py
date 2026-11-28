"""The window icon: its file ships and loads, and a missing or unreadable one only
costs the icon (the game starts with the default) instead of aborting startup."""

import logging

import pygame
import pytest

from app.game import Game, WINDOW_ICON, set_window_icon
from pygamine import Application


def test_window_icon_is_a_square_image():
    surface = pygame.image.load(WINDOW_ICON)
    assert surface.get_width() == surface.get_height() >= 32


def test_set_window_icon_passes_the_loaded_image_on(monkeypatch):
    shown = []
    monkeypatch.setattr(pygame.display, "set_icon", shown.append)
    set_window_icon()
    assert len(shown) == 1
    assert shown[0].get_size() == pygame.image.load(WINDOW_ICON).get_size()


def test_missing_window_icon_is_logged_and_skipped(monkeypatch, tmp_path, caplog):
    shown = []
    monkeypatch.setattr(pygame.display, "set_icon", shown.append)
    with caplog.at_level(logging.WARNING):
        set_window_icon(tmp_path / "missing.png")
    assert shown == []
    assert "window icon" in caplog.text


def test_unreadable_window_icon_is_logged_and_skipped(monkeypatch, tmp_path, caplog):
    shown = []
    monkeypatch.setattr(pygame.display, "set_icon", shown.append)
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not a png")
    with caplog.at_level(logging.WARNING):
        set_window_icon(broken)
    assert shown == []
    assert "window icon" in caplog.text


def test_set_icon_failure_is_logged_and_skipped(monkeypatch, caplog):
    def refuse(icon):
        raise pygame.error("no video")

    monkeypatch.setattr(pygame.display, "set_icon", refuse)
    with caplog.at_level(logging.WARNING):
        set_window_icon()
    assert "window icon" in caplog.text


class _Stop(Exception):
    pass


def _calls_during_construction(monkeypatch, web_on):
    calls = []
    monkeypatch.setattr(
        Application, "_set_windows_dpi_aware", staticmethod(lambda: calls.append("dpi"))
    )
    monkeypatch.setattr(pygame.display, "set_icon", lambda icon: calls.append("icon"))

    def stop(self, *args, **kwargs):
        raise _Stop

    monkeypatch.setattr(Application, "__init__", stop)
    monkeypatch.setattr("app.game.web.is_web", lambda: web_on)
    with pytest.raises(_Stop):
        Game()
    return calls


def test_process_is_dpi_aware_before_the_icon_is_set(monkeypatch):
    assert _calls_during_construction(monkeypatch, web_on=False) == ["dpi", "icon"]


def test_the_browser_sets_no_window_icon(monkeypatch):
    assert _calls_during_construction(monkeypatch, web_on=True) == []
