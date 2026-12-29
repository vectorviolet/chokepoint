"""The exact content of settings.json (`Game.save_settings()`): its keys and
values are a player's file on disk, so a refactor of the settings code must not
change them. On a real Game() (saves in a temporary directory)."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from app.settings_tabs import TOGGLE_SETTINGS
from pygamine import SaveStore
from util.config_loader import load_settings


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def saved(game) -> dict:
    game.save_settings()
    return game.settings_store.load()


def test_the_defaults_are_saved_under_these_keys_and_values(game):
    gameplay = load_settings()["gameplay"]
    assert saved(game) == {
        **game.window_settings(),
        "master_volume": 1.0,
        "music_volume": 1.0,
        "sfx_volume": 1.0,
        "music_on": True,
        "auto_pause_between_waves": False,
        "keep_placing": False,
        "language": "en",
        "frame_rate": "screen",
        "ui_scale": 100,
        "key_bindings": {
            "move_up": "w",
            "move_down": "s",
            "move_left": "a",
            "move_right": "d",
            "start_pause": "space",
            "keep_placing": "left shift",
            "hide_hud": "tab",
            "tower_1": "1",
            "tower_2": "2",
            "tower_3": "3",
            "tower_4": "4",
            "upgrade_planes": "u",
            "upgrade_tower": "e",
            "sell_tower": "x",
            "repair_all": "r",
            "game_speed": "f",
            "pause_after_round": "p",
        },
        **{key: gameplay[key] for key in TOGGLE_SETTINGS},
        "scroll_speed": 100,
        "drag_speed": 100,
    }


def test_every_setting_changed_is_saved_under_the_same_keys(game):
    game.audio.set_master_volume(0.25)
    game.audio.set_music_volume(0.5)
    game.audio.set_sfx_volume(0.75)
    game.audio.pause_music()
    game.auto_pause = True
    game.keep_placing = True
    game.set_language("tr")
    game.frame_rate = 90
    game._set_ui_scale(125)
    for key in TOGGLE_SETTINGS:
        game.set_toggle(key, not game.toggles[key])
    game.set_camera_speed("scroll_speed", 150)
    game.set_camera_speed("drag_speed", 50)
    game.key_bindings.rebind("upgrade_planes", pygame.K_i)
    game.key_bindings.swap("tower_1", "tower_2")

    gameplay = load_settings()["gameplay"]
    assert saved(game) == {
        **game.window_settings(),
        "master_volume": 0.25,
        "music_volume": 0.5,
        "sfx_volume": 0.75,
        "music_on": False,
        "auto_pause_between_waves": True,
        "keep_placing": True,
        "language": "tr",
        "frame_rate": 90,
        "ui_scale": 125,
        "key_bindings": {
            "move_up": "w",
            "move_down": "s",
            "move_left": "a",
            "move_right": "d",
            "start_pause": "space",
            "keep_placing": "left shift",
            "hide_hud": "tab",
            "tower_1": "2",
            "tower_2": "1",
            "tower_3": "3",
            "tower_4": "4",
            "upgrade_planes": "i",
            "upgrade_tower": "e",
            "sell_tower": "x",
            "repair_all": "r",
            "game_speed": "f",
            "pause_after_round": "p",
        },
        **{key: not gameplay[key] for key in TOGGLE_SETTINGS},
        "scroll_speed": 150,
        "drag_speed": 50,
    }
