"""A grayed plane upgrade or Repair all button looks the same under the mouse
as without it (#276), in a real Game() with real mouse motion, by the pixels."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from gameplay.towers import TowerFactory
from pygamine import SaveStore

BUTTONS = ("upgrade_plane_button", "repair_all_button")
AWAY = (400, 300)  # on the map: no edge scrolling


@pytest.fixture
def mouse(monkeypatch):
    state = {"pos": AWAY}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: state["pos"])
    return state


@pytest.fixture
def game(monkeypatch, tmp_path, mouse, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    g = Game()
    g._start_new_game()
    g.towers.clear()
    g.enemies.clear()
    return g


def add_wreck(game):
    tower = TowerFactory.create(
        2,
        10,
        10,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
    )
    game.towers.append(tower)
    tower.decrease_hp(tower.hp, game)


def set_money(game, money):
    gs = game.game_state
    if gs.money > money:
        gs.decrease_money(gs.money - money)
    else:
        gs.increase_money(money - gs.money)
    game.hud.update(16)


def move(game, mouse, pos):
    mouse["pos"] = pos
    game.mouse.update()
    game.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0)))


def pixels(game, name):
    game.draw()
    rect = game.panel_manager["game"][name].rect
    return pygame.image.tobytes(game.window.subsurface(rect), "RGB")


def idle_and_hovered(game, mouse, name):
    move(game, mouse, AWAY)
    idle = pixels(game, name)
    move(game, mouse, game.panel_manager["game"][name].rect.center)
    return idle, pixels(game, name)


@pytest.mark.parametrize("name", BUTTONS)
def test_a_grayed_button_does_not_light_up(game, mouse, name):
    set_money(game, 0)
    if name == "repair_all_button":
        add_wreck(game)

    idle, hovered = idle_and_hovered(game, mouse, name)

    assert hovered == idle


def test_repair_all_with_money_and_no_wreck_does_not_light_up(game, mouse):
    set_money(game, 100_000)

    idle, hovered = idle_and_hovered(game, mouse, "repair_all_button")

    assert hovered == idle


@pytest.mark.parametrize("name", BUTTONS)
def test_a_usable_button_lights_up(game, mouse, name):
    add_wreck(game)
    set_money(game, 100_000)

    idle, hovered = idle_and_hovered(game, mouse, name)

    assert hovered != idle


@pytest.mark.parametrize("name", BUTTONS)
def test_the_look_changes_under_a_resting_mouse(game, mouse, name):
    add_wreck(game)
    set_money(game, 0)
    gray_idle, gray_hovered = idle_and_hovered(game, mouse, name)

    set_money(game, 100_000)  # the mouse stays on the button
    lit = pixels(game, name)
    set_money(game, 0)
    gray_again = pixels(game, name)
    set_money(game, 100_000)
    idle, hovered = idle_and_hovered(game, mouse, name)

    assert gray_hovered == gray_again == gray_idle
    assert lit == hovered != idle  # as if the mouse had just arrived
