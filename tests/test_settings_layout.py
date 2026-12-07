"""The Settings screen's layout: the title and tabs sit in the same place on
every tab, and no row touches the logo, Back or Reset, in both languages, at
both window sizes, whether Settings was opened from the main menu or the pause
menu; each value reads as belonging to its own label."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from app.settings_tabs import DISPLAY_ROWS, SETTINGS_TABS
from pygamine import SaveStore

SIZES = [(1920, 1080), (1280, 720)]
TABS = [tab.key for tab in SETTINGS_TABS if tab.shown]


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def open_tab(game, tab, origin):
    if origin == "game":
        game._start_new_game()
    game._open_settings(origin)
    game._show_settings_tab(tab)
    assert game.panel_manager.current_panel == "settings"


def shown(game, tab):
    """The rects of the settings objects that are drawn on `tab`."""
    return {
        name: obj.rect
        for name, obj in game.panel_manager["settings"].items()
        if obj.active and obj.rect.width and obj.rect.height
    }


@pytest.mark.parametrize("origin", ["main_menu", "game"])
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
@pytest.mark.parametrize("tab", TABS)
def test_nothing_touches_the_logo_back_or_reset(game, tab, language, size, origin):
    resize(game, size)
    game.set_language(language)
    open_tab(game, tab, origin)
    rects = shown(game, tab)
    logo = rects["logo"]
    back, reset = rects["back"], rects["reset"]
    title = rects["settings_title_text"]
    assert logo.bottom <= title.top
    row_names = [
        n
        for n in rects
        if n.startswith(f"{tab}_tab") is False
        and n not in ("logo", "back", "reset", "settings_title_text")
        and not n.startswith(("tab_", "back_", "reset_", "music_"))
        and not n.endswith("_tab")
    ]
    assert row_names
    for name in row_names:
        for other in (logo, back, reset):
            assert not rects[name].colliderect(other), (name, tab, language, size)
    for name in row_names:
        assert rects[name].top >= rects["tab_display_button"].bottom, name


@pytest.mark.parametrize("size", SIZES)
def test_the_title_and_tabs_are_in_the_same_place_on_every_tab(game, size):
    resize(game, size)
    seen = set()
    for tab in TABS:
        open_tab(game, tab, "main_menu")
        panel = game.panel_manager["settings"]
        seen.add(
            tuple(
                tuple(panel[n].rect)
                for n in (
                    "settings_title_text",
                    *(f"tab_{t}_button" for t in TABS),
                )
            )
        )
    assert len(seen) == 1


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_each_display_value_is_nearer_its_own_label_than_the_next_one(
    game, language, size
):
    resize(game, size)
    game.set_language(language)
    open_tab(game, "display", "main_menu")
    panel = game.panel_manager["settings"]
    for row, following in zip(DISPLAY_ROWS, DISPLAY_ROWS[1:]):
        label = panel[f"{row}_label_text"].rect
        value = panel[f"{row}_value_text"].rect
        next_label = panel[f"{following}_label_text"].rect
        own = value.centery - label.centery
        other = next_label.centery - value.centery
        assert own + 6 * size[1] // 1080 < other, (row, own, other)


def test_the_display_rows_use_the_game_tabs_pitch(game):
    open_tab(game, "display", "main_menu")
    panel = game.panel_manager["settings"]
    display = [panel[f"{row}_label_text"].rect.top for row in DISPLAY_ROWS]
    game_rows = ("skip_intro", "pause_on_focus_loss")
    game_tops = [panel[f"{row}_label_text"].rect.top for row in game_rows]
    assert {b - a for a, b in zip(display, display[1:])} == {
        game_tops[1] - game_tops[0]
    }


def test_the_tab_buttons_keep_their_distance_to_the_rows(game):
    """The tabs and every tab's first row moved up together."""
    panel = game.panel_manager["settings"]
    gaps = set()
    for tab, first in (("display", "window_size"), ("game", "skip_intro")):
        open_tab(game, tab, "main_menu")
        gaps.add(
            panel[f"{first}_label_text"].rect.top
            - panel["tab_display_button"].rect.bottom
        )
    assert len(gaps) == 1
