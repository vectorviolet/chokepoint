"""The window icon: its file ships and loads, and a missing or unreadable one only
costs the icon (the game starts with the default) instead of aborting startup."""

import logging

import pygame

from app.game import WINDOW_ICON, set_window_icon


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
