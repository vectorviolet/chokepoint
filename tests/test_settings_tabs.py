"""The Settings tabs, on a real Game: only the open tab's rows show, hidden
rows can't be clicked or focused, reset covers every tab, saving still works."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from app.settings_tabs import SETTINGS_TABS
from app.volume_settings import VOLUME_SETTINGS
from pygamine import SaveStore

AUDIO_ROWS = [
    name
    for v in VOLUME_SETTINGS
    for name in (v.slider, v.label, v.slider.replace("slider", "label_text"))
]
DISPLAY_ROWS = [
    "window_size_back_button",
    "window_size_next_button",
    "window_mode_back_button",
    "window_mode_next_button",
    "window_size_value_text",
    "window_mode_value_text",
]


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    g = Game()
    g.settings_screen.open("main_menu")
    return g


def panel(game):
    return game.panel_manager["settings"]


def click(game, obj):
    game.mouse.position = obj.rect.center
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=obj.rect.center))


def key_up(game, key):
    """A whole press: a release only counts if the key went down here."""
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(pygame.event.Event(kind, key=key))


def test_opens_on_display_with_only_its_rows(game):
    p = panel(game)
    assert game.panel_manager.current_panel == "settings"
    assert game.settings_screen.tabs.active == "display"
    assert all(p[n].active for n in DISPLAY_ROWS)
    assert not any(p[n].active for n in AUDIO_ROWS)


def test_clicking_a_tab_shows_only_its_rows(game):
    p = panel(game)
    click(game, p["tab_audio_button"])
    assert game.settings_screen.tabs.active == "audio"
    assert all(p[n].active for n in AUDIO_ROWS)
    assert not any(p[n].active for n in DISPLAY_ROWS)


def test_a_tab_button_is_visible_exactly_when_the_tab_is_shown(game):
    p = panel(game)
    for tab in SETTINGS_TABS:
        assert p[tab.button].active == tab.shown
    click(game, p["tab_controls_button"])
    assert game.settings_screen.tabs.active == "controls"


def test_active_tab_button_is_highlighted(game):
    p = panel(game)
    assert p["tab_display_button"]._state == "selected"
    assert p["tab_audio_button"]._state is None
    click(game, p["tab_audio_button"])
    assert p["tab_audio_button"]._state == "selected"
    assert p["tab_display_button"]._state is None


def test_hidden_rows_are_not_clickable(game):
    p = panel(game)
    click(game, p["tab_audio_button"])
    steps = []
    game.cycle_resolution = steps.append
    click(game, p["window_size_next_button"])  # on DISPLAY, which is hidden now
    assert steps == []


def test_visible_rows_still_work(game):
    p = panel(game)
    steps = []
    game.cycle_resolution = steps.append
    click(game, p["window_size_next_button"])
    assert steps == [1]


def test_focus_order_covers_tabs_and_open_tab_rows_only(game):
    p = panel(game)
    buttons = game.settings_screen.controller.buttons
    assert buttons[:4] == [
        p["tab_display_button"],
        p["tab_audio_button"],
        p["tab_game_button"],
        p["tab_controls_button"],
    ]
    assert "window_size" in game.settings_screen.tabs.stop_names()
    assert p["window_size_next_button"] not in buttons  # the row is the stop
    assert p["skip_intro_check_button"] not in buttons  # the GAME tab's row
    assert p["edge_scroll_check_button"] not in buttons  # the CONTROLS tab's row
    assert p["back"] in buttons and p["reset"] in buttons
    click(game, p["tab_audio_button"])
    buttons = game.settings_screen.controller.buttons
    assert "window_size" not in game.settings_screen.tabs.stop_names()
    assert buttons[:4] == [
        p["tab_display_button"],
        p["tab_audio_button"],
        p["tab_game_button"],
        p["tab_controls_button"],
    ]


def test_keyboard_moves_focus_and_selects_a_tab(game):
    p = panel(game)
    assert p["tab_display_button"].focused
    key_up(game, pygame.K_DOWN)
    assert p["tab_audio_button"].focused
    key_up(game, pygame.K_RETURN)
    assert game.settings_screen.tabs.active == "audio"
    assert p["tab_audio_button"].focused
    assert sum(b.focused for b in game.settings_screen.controller.buttons) == 1


def test_reopening_settings_starts_on_display(game):
    click(game, panel(game)["tab_audio_button"])
    game.settings_screen.open("game")
    assert game.settings_screen.tabs.active == "display"
    assert game.settings_screen.return_panel == "game"


def test_reset_to_default_resets_every_tab(game):
    p = panel(game)
    game.audio.set_master_volume(0.2)
    click(game, p["reset"])
    click(game, p["reset_confirm"])
    defaults = game._default_audio_settings
    assert game.audio.master_volume() == defaults["master_volume"]
    assert game.audio.sfx_volume() == defaults["sfx_volume"]
    assert game.audio.music_volume() == defaults["music_volume"]
    assert p["master_volume_slider"].value == defaults["master_volume"]


def test_volumes_save_and_load(game):
    game.audio.set_sfx_volume(0.3)
    game.settings_screen.leave()
    again = Game()
    assert again.audio.sfx_volume() == pytest.approx(0.3)


def press_and_release(game, obj):
    """The two halves of a click, with the mouse over `obj`."""
    game.mouse.position = obj.rect.center
    down = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=obj.rect.center)
    up = pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=obj.rect.center)
    return down, up


def test_a_press_on_a_button_that_gets_hidden_does_not_complete_later(game):
    p = panel(game)
    steps = []
    game.cycle_resolution = steps.append
    down, up = press_and_release(game, p["window_size_next_button"])
    game.handle_event(down)  # pressed while DISPLAY is shown
    game.settings_screen.show_tab("audio")
    game.handle_event(up)  # released while it's hidden: forgotten
    game.settings_screen.show_tab("display")
    game.handle_event(up)  # a lone release over it must do nothing
    assert steps == []


def test_hover_of_a_hidden_tabs_buttons_is_cleared(game):
    p = panel(game)
    button = p["window_mode_next_button"]
    button.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=button.rect.center),
        button.rect.center,
    )
    assert button._hovered
    game.settings_screen.show_tab("audio")
    assert not button._hovered


@pytest.mark.parametrize("tab", ["display", "audio"])
def test_a_canvas_rebuild_keeps_the_keyboard_focus(game, tab):
    game.settings_screen.show_tab(tab)
    controller = game.settings_screen.controller
    target = controller.buttons[-1]  # Reset, on both tabs
    controller.buttons[0].focused = False
    target.focused = True
    name = game.settings_screen.tabs.name_of(target)
    game._reflow_panels(game.window.get_size())
    rebuilt = game.panel_manager["settings"][name]
    assert rebuilt is not target
    assert game.settings_screen.controller.focused is rebuilt
    assert sum(b.focused for b in game.settings_screen.controller.buttons) == 1
    assert game.settings_screen.tabs.active == tab


def test_focus_on_a_row_survives_a_rebuild(game):
    screen = game.settings_screen
    screen.build_controller("window_size")
    game._reflow_panels(game.window.get_size())
    assert screen.focused_button() == "window_size"
    assert screen.controller.focused is screen.tabs.stop("window_size")
    assert sum(b.focused for b in screen.controller.buttons) == 1
