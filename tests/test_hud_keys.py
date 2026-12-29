"""The keys of the speed button (F) and the hourglass (P): they do what their
buttons do, as plain presses, and old saved bindings keep the player's keys."""

from functools import partial

import pygame
import pytest
from pygamine import SaveStore

import app.game
from app.game import Game
from app.key_bindings import ACTIONS, KeyBindings


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    g = Game()
    g._start_new_game()
    g.played = []
    monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
    return g


def press(game, key, mod=0, **extra):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, **extra))


def panel(game):
    return game.panel_manager["game"]


def state(game):
    return game.game_state.speed, game.auto_pause


def test_f_steps_the_speed_like_the_button(game):
    seen = []
    for _ in range(3):
        press(game, pygame.K_f)
        seen.append((game.game_state.speed, panel(game)["speed_toggle_button"].state))
    assert seen == [(2, "x2_active"), (4, "x4_active"), (1, None)]
    assert len(game.played) == 3  # the button's click


def test_p_flips_the_hourglass_and_saves_it(game):
    before = game.auto_pause
    press(game, pygame.K_p)
    assert game.auto_pause != before
    button = panel(game)["auto_pause_button"]
    assert button.state == ("enabled" if game.auto_pause else None)
    assert game.settings_snapshot()["auto_pause_between_waves"] == game.auto_pause
    assert len(game.played) == 1
    press(game, pygame.K_p)
    assert game.auto_pause == before


@pytest.mark.parametrize("key", [pygame.K_f, pygame.K_p])
@pytest.mark.parametrize(
    "extra",
    [{"repeat": True}, {"mod": pygame.KMOD_CTRL}, {"mod": pygame.KMOD_ALT}],
)
def test_only_a_plain_press_counts(game, key, extra):
    before = state(game)
    press(game, key, **extra)
    assert state(game) == before


def test_they_work_with_the_hud_hidden(game):
    press(game, pygame.K_TAB)
    assert not game.hud_slide.shown
    auto = game.auto_pause
    press(game, pygame.K_f)
    press(game, pygame.K_p)
    assert state(game) == (2, not auto)


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_they_wait_behind_a_popup(game, popup):
    before = state(game)
    getattr(game, popup).open()
    press(game, pygame.K_f)
    press(game, pygame.K_p)
    assert state(game) == before


def test_they_follow_a_rebind(game):
    assert game.key_bindings.rebind("game_speed", pygame.K_k) is None
    press(game, pygame.K_f)
    assert game.game_state.speed == 1
    press(game, pygame.K_k)
    assert game.game_state.speed == 2


def old_bindings(**changes):
    data = KeyBindings().to_dict()
    del data["game_speed"], data["pause_after_round"]
    return {**data, **changes}


def test_an_old_settings_file_gets_f_and_p(game):
    bindings = KeyBindings()
    assert bindings.load(old_bindings(upgrade_planes="i"))
    assert bindings.key_for("game_speed") == pygame.K_f
    assert bindings.key_for("pause_after_round") == pygame.K_p


@pytest.mark.parametrize(
    "changes",
    [
        {"upgrade_planes": "f"},
        {"upgrade_planes": "p"},
        {"upgrade_planes": "f", "move_up": "p"},
        {"upgrade_planes": "f", "move_up": "p", "move_down": "t", "move_left": "y"},
    ],
)
def test_a_player_using_f_or_p_keeps_it_and_the_new_action_gets_a_spare(game, changes):
    bindings = KeyBindings()
    assert bindings.load(old_bindings(**changes))
    saved = bindings.to_dict()
    assert {name: saved[name] for name in changes} == changes
    assert len(set(saved.values())) == len(saved)
    # A spare is never any action's default.
    defaults = {pygame.key.name(a.default) for a in ACTIONS if a.default is not None}
    for name, default in (("game_speed", "f"), ("pause_after_round", "p")):
        if default in changes.values():
            assert saved[name] not in defaults
        else:
            assert saved[name] == default
