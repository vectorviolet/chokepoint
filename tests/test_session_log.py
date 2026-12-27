"""The session log (#263): where it is set up, the Logs button and what a
session writes."""

import logging
import runpy
import sys
from functools import partial

import pygame
import pytest
from pygamine import SaveStore, logs

import app.game
from util import session_log


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    return app.game.Game(seed=1)


def open_game_tab(game):
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab("game")
    return game.panel_manager["settings"]


def click(game, obj):
    for event_type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.mouse.position = pygame.math.Vector2(obj.rect.center)
        game.handle_event(pygame.event.Event(event_type, pos=obj.rect.center, button=1))


def test_the_logs_button_opens_the_logs_folder(game, monkeypatch):
    opened = []
    monkeypatch.setattr(logs, "open_logs_folder", lambda: opened.append(True))
    panel = open_game_tab(game)

    assert panel["logs_row"].active
    click(game, panel["logs_open_button"])

    assert opened == [True]


def test_without_a_folder_to_open_there_is_no_logs_row(monkeypatch, tmp_path):
    monkeypatch.setattr(logs, "can_open_logs_folder", lambda: False)
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    opened = []
    monkeypatch.setattr(logs, "open_logs_folder", lambda: opened.append(True))
    game = app.game.Game(seed=1)
    panel = open_game_tab(game)

    assert not panel["logs_row"].active
    assert panel["logs_open_button"] not in game.settings_screen.controller.buttons
    click(game, panel["logs_open_button"])

    assert opened == []


def test_a_session_logs_the_run_and_the_saves(game, caplog):
    caplog.set_level(logging.INFO)

    game._start_new_game()
    game._save_game()
    game._load_game()
    game._on_wave_cleared()
    game._leave_run_for_main_menu(save=False)
    game.save_settings()
    game._trigger_game_over()

    for expected in (
        "Run started (new game): wave 1,",
        "Saving the run at wave 1",
        "Run started (loaded from the save): wave 1,",
        "Wave 1 cleared",
        "Left the run at wave 1",
        "Saving the settings",
        "Run lost at wave 1",
    ):
        assert expected in caplog.text


def test_an_unreadable_save_is_logged(game, caplog):
    game.save_store.path.write_text("{ broken", encoding="utf-8")

    game._load_game()

    assert "There is no readable saved run" in caplog.text


def test_closing_the_window_during_the_splash_ends_the_log_session(game, monkeypatch):
    ended = []
    monkeypatch.setattr(logs, "end_session", lambda: ended.append(True))

    def quit_during_splash(*args):
        raise SystemExit

    game.splash = type("Splash", (), {"run": quit_during_splash})()

    with pytest.raises(SystemExit):
        game.show_splash()

    assert ended == [True]


def test_the_log_is_set_up_with_the_version_of_the_version_label(monkeypatch):
    calls = []
    monkeypatch.setattr(logs, "setup", lambda *args: calls.append(args))
    monkeypatch.setattr(session_log, "game_version", lambda: "v9.9.9-dev")

    session_log.start_session_log()

    assert calls == [("chokepoint", "v9.9.9-dev")]


def test_the_desktop_entry_point_sets_up_the_log_and_runs_guarded(monkeypatch):
    calls = []
    monkeypatch.setattr(session_log, "start_session_log", lambda: calls.append("log"))
    monkeypatch.setattr(logs, "run_guarded", lambda main: calls.append("run"))
    monkeypatch.chdir(".")  # the entry point changes it: restored afterwards
    monkeypatch.setattr(sys, "path", list(sys.path))

    runpy.run_path("__main__.py", run_name="__main__")

    assert calls == ["log", "run"]
