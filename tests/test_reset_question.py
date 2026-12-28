"""Settings' Reset to default asks first (#284), and a popup leaves nothing
behind it lit, on a real Game() (desktop and the fake browser)."""

from functools import partial

import pygame
import pytest
from pygamine import SaveStore

import app.game
from app.game import Game

ENTER, ESC, RIGHT = pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_RIGHT
DOWN = pygame.K_DOWN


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


# -- a mouse press held as the question opens by keyboard -----------------------


def ask_by_keyboard(game):
    """Down to the last row and Back, over to Reset, Enter."""
    screen = game.settings_screen
    for _ in range(10):
        if screen.focused_button() == "back":
            break
        tap(game, DOWN)
    tap(game, RIGHT)
    assert screen.focused_button() == "reset"
    tap(game, ENTER)
    assert screen.is_asking_reset


def close_by(game, how):
    if how == "esc":
        tap(game, ESC)
    elif how == "cancel":
        tap(game, ENTER)
    else:
        tap(game, RIGHT)
        tap(game, ENTER)
    assert not game.settings_screen.is_asking_reset


def release(game, position):
    mouse(game, pygame.MOUSEBUTTONUP, position, button=1)


@pytest.mark.parametrize("released", ["during", "after"])
@pytest.mark.parametrize("how", ["esc", "cancel", "confirm"])
@pytest.mark.parametrize(
    "tab, name",
    [("audio", "master_volume_slider"), ("controls", "scroll_speed_slider")],
)
def test_a_held_slider_is_let_go_as_the_question_opens(game, tab, name, how, released):
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab(tab, focus_tab=True)
    slider = settings(game)[name]
    middle = slider.rect.center
    mouse(game, pygame.MOUSEMOTION, middle, buttons=(0, 0, 0))
    mouse(game, pygame.MOUSEBUTTONDOWN, middle, button=1)
    ask_by_keyboard(game)
    mouse(game, pygame.MOUSEMOTION, slider.rect.midright, buttons=(1, 0, 0))
    if released == "during":
        release(game, slider.rect.midright)
    close_by(game, how)
    if released == "after":
        release(game, slider.rect.midright)
    value = slider.value
    mouse(game, pygame.MOUSEMOTION, slider.rect.midleft, buttons=(0, 0, 0))
    assert slider.value == value
    assert value != 0
    assert game.settings_screen.tabs._dragged_row is None


@pytest.mark.parametrize("how", ["esc", "cancel", "confirm"])
@pytest.mark.parametrize("name", ["back", "ui_scale_next_button"])
def test_a_held_button_does_not_act_after_the_question(game, name, how):
    game.settings_screen.open("main_menu")
    step = game.ui_scale_step
    position = settings(game)[name].rect.center
    mouse(game, pygame.MOUSEMOTION, position, buttons=(0, 0, 0))
    mouse(game, pygame.MOUSEBUTTONDOWN, position, button=1)
    ask_by_keyboard(game)
    close_by(game, how)
    release(game, position)
    assert game.panel_manager.current_panel == "settings"
    assert game.ui_scale_step == step
