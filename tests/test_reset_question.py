"""Settings' Reset to default asks first (#284), and a popup leaves nothing
behind it lit, on a real Game() (desktop and the fake browser)."""

from functools import partial

import pygame
import pytest
from pygamine import SaveStore

import app.game
from app.game import Game

ENTER, ESC, RIGHT = pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_RIGHT


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def send(game, *events):
    pygame.event.clear()
    for event in events:
        pygame.event.post(event)
    game._handle_events()
    game.update()


def tap(game, key):
    send(
        game,
        pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0),
    )
    send(game, pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0))


def mouse(game, kind, position, **fields):
    game.mouse.position = position
    send(game, pygame.event.Event(kind, pos=position, **fields))


def click(game, position):
    mouse(game, pygame.MOUSEMOTION, position, buttons=(0, 0, 0))
    mouse(game, pygame.MOUSEBUTTONDOWN, position, button=1)
    mouse(game, pygame.MOUSEBUTTONUP, position, button=1)


def settings(game):
    return game.panel_manager["settings"]


def ask(game):
    """Opens Settings with a changed setting and clicks Reset."""
    game.settings_screen.open("main_menu")
    game.set_toggle("show_fps", True)
    click(game, settings(game)["reset"].rect.center)
    assert game.settings_screen.is_asking_reset


def test_reset_asks_first_with_cancel_focused(game):
    ask(game)
    assert game.toggles["show_fps"]
    assert settings(game)["reset_cancel"].focused
    assert settings(game)["reset_popup_bg"].active
    tap(game, ENTER)
    assert not game.settings_screen.is_asking_reset
    assert game.toggles["show_fps"]


def test_esc_cancels_and_stays_on_settings(game):
    ask(game)
    tap(game, ESC)
    assert not game.settings_screen.is_asking_reset
    assert game.panel_manager.current_panel == "settings"
    assert game.toggles["show_fps"]


@pytest.mark.parametrize("how", ["mouse", "keys"])
def test_reset_acts_on_confirm(game, how):
    ask(game)
    if how == "mouse":
        click(game, settings(game)["reset_confirm"].rect.center)
    else:
        tap(game, RIGHT)
        assert settings(game)["reset_confirm"].focused
        tap(game, ENTER)
    assert not game.settings_screen.is_asking_reset
    assert not game.toggles["show_fps"]


def test_nothing_behind_the_question_is_lit_or_takes_the_mouse(game):
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab("audio")
    slider = settings(game)["master_volume_slider"]
    before = game.audio.master_volume
    click(game, settings(game)["reset"].rect.center)
    mouse(game, pygame.MOUSEMOTION, slider.rect.midleft, buttons=(0, 0, 0))
    mouse(game, pygame.MOUSEBUTTONDOWN, slider.rect.midleft, button=1)
    mouse(game, pygame.MOUSEBUTTONUP, slider.rect.midleft, button=1)
    assert game.audio.master_volume == before
    assert not settings(game)["reset"].highlighted
    assert not settings(game)["back"].highlighted
    assert settings(game)["settings_backdrop"].hot_row is None
    assert settings(game)["settings_backdrop"].hot_tab is None


def test_the_question_survives_a_panel_rebuild(game):
    ask(game)
    tap(game, RIGHT)
    game._reflow_panels(game.size)
    game.update()
    assert game.settings_screen.is_asking_reset
    assert settings(game)["reset_confirm"].focused
    assert not settings(game)["reset"].highlighted


def test_a_hud_button_is_not_lit_behind_the_pause_menu(game):
    game.select_save_slot(1)
    game._start_new_game()
    game.update()
    button = game.panel_manager["game"]["menu_button"]
    mouse(game, pygame.MOUSEMOTION, button.rect.center, buttons=(0, 0, 0))
    assert button.highlighted
    click(game, button.rect.center)
    assert game.pause_panel.is_open
    mouse(game, pygame.MOUSEMOTION, button.rect.center, buttons=(0, 0, 0))
    assert not button.highlighted
    tap(game, ESC)
    mouse(game, pygame.MOUSEMOTION, button.rect.center, buttons=(0, 0, 0))
    assert button.highlighted
