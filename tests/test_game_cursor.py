"""The mouse cursor (issue #172): which of the pointer, hand and crosshair shows
where, and that each sprite's hotspot sits on the point a click lands. In a real
Game() with saves in a temporary directory."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from gameplay.towers import TowerFactory
from pygame.math import Vector2
from gameplay.combat.enemy import Enemy
from pygamine import SaveStore
from ui.tower_actions import TowerActionButtons
from ui.game_hud import MAXED
from ui.game_cursor import (
    CROSSHAIR,
    CURSOR_STATES,
    BUY_BUTTON,
    FIXED_KEY,
    HAND,
    LOCK,
    OVERLAYS,
    PLACE,
    POINTER,
    SELECT,
    choose_state,
    is_over_widget,
)

# ── the choice ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("over_widget", "target", "expected"),
    [
        (False, None, POINTER),
        (True, None, HAND),
        (False, PLACE, CROSSHAIR),
        (False, SELECT, HAND),
        (True, PLACE, HAND),  # a button wins over the map under it
        (True, SELECT, HAND),
        (False, BUY_BUTTON, HAND),
        (False, FIXED_KEY, LOCK),
    ],
)
def test_choose_state(over_widget, target, expected):
    assert choose_state(over_widget=over_widget, target=target) == expected


# ── the hotspots ─────────────────────────────────────────────────────────────


def opaque_rows(assets, state):
    """The sprite's opaque pixels as {y: (first x, last x)}."""
    image = assets.get_image(CURSOR_STATES[state][0])
    rows = {}
    for y in range(image.get_height()):
        xs = [x for x in range(image.get_width()) if image.get_at((x, y)).a > 0]
        if xs:
            rows[y] = (xs[0], xs[-1])
    return image, rows


def test_every_hotspot_is_inside_its_sprite(assets):
    for state, (key, (x, y)) in CURSOR_STATES.items():
        image = assets.get_image(key)
        assert 0 <= x < image.get_width() and 0 <= y < image.get_height(), state


def test_the_pointer_hotspot_is_on_the_arrow_tip(assets):
    image, rows = opaque_rows(assets, POINTER)
    x, y = CURSOR_STATES[POINTER][1]
    tip_row = min(rows)
    assert y == tip_row  # the topmost row of the arrow
    assert rows[tip_row][0] <= x <= rows[tip_row][1]  # on its opaque pixels
    assert image.get_at((x, y)).a > 0


def test_the_hand_hotspot_is_on_the_fingertip(assets):
    image, rows = opaque_rows(assets, HAND)
    x, y = CURSOR_STATES[HAND][1]
    tip_row = min(rows)
    assert y == tip_row  # the pointing finger is the topmost part of the hand
    assert rows[tip_row][0] <= x <= rows[tip_row][1]
    assert image.get_at((x, y)).a > 0


def test_the_lock_hotspot_is_its_middle(assets):
    image, rows = opaque_rows(assets, LOCK)
    x, y = CURSOR_STATES[LOCK][1]
    left = min(first for first, _ in rows.values())
    right = max(last for _, last in rows.values())
    assert abs(x - (left + right) / 2) <= 0.5
    assert abs(y - (min(rows) + max(rows)) / 2) <= 0.5
    assert image.get_at((x, y)).a > 0


def test_the_crosshair_hotspot_is_its_center(assets):
    image, rows = opaque_rows(assets, CROSSHAIR)
    x, y = CURSOR_STATES[CROSSHAIR][1]
    left = min(first for first, _ in rows.values())
    right = max(last for _, last in rows.values())
    top, bottom = min(rows), max(rows)
    # Pixel centers: the middle of an even-sized sprite lies between two pixels.
    assert abs(x - (left + right) / 2) <= 0.5
    assert abs(y - (top + bottom) / 2) <= 0.5
    assert image.get_at((x, y)).a == 0  # the gap in the middle of the cross


# ── in a real Game ───────────────────────────────────────────────────────────


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])
    g = Game()
    g.test_mouse = mouse
    return g


def state_at(game, pos):
    """The cursor state after one frame with the mouse at `pos`."""
    game.test_mouse["pos"] = pos
    game.mouse.update()
    if game.panel_manager.current_panel == "game":
        game._update_game(0)
    game._update_cursor()
    return game.mouse.cursor_state


def center(game, name, panel="game"):
    return game.panel_manager[panel][name].rect.center


def test_the_game_starts_with_the_pointer(game):
    assert game.mouse.cursor_state == POINTER


def test_a_menu_button_shows_the_hand_and_bare_menu_the_pointer(game):
    assert state_at(game, center(game, "play", "main_menu")) == HAND
    assert state_at(game, (3, 3)) == POINTER


def test_update_chooses_the_state_every_frame(game):
    game.test_mouse["pos"] = center(game, "play", "main_menu")
    game.mouse.update()  # the main loop reads the mouse before update()
    game.update()
    assert game.mouse.cursor_state == HAND
    game.test_mouse["pos"] = (3, 3)
    game.mouse.update()
    game.update()
    assert game.mouse.cursor_state == POINTER


def test_a_settings_slider_shows_the_hand(game):
    game.panel_manager.current_panel = "settings"
    game.settings_screen.tabs.select("audio")
    slider = game.panel_manager["settings"]["master_volume_slider"]
    assert slider.active
    assert state_at(game, slider.rect.center) == HAND


def test_a_button_of_a_closed_settings_tab_does_not_count(game):
    game.panel_manager.current_panel = "settings"
    game.settings_screen.tabs.select("audio")
    row_button = game.panel_manager["settings"]["window_size_next_button"]  # DISPLAY
    assert not row_button.active
    assert state_at(game, row_button.rect.center) == POINTER


def test_overlay_names_are_real_objects(game):
    names = set().union(
        *(set(game.panel_manager[p]._objects) for p in game.panel_manager.keys())
    )
    assert OVERLAYS <= names


@pytest.mark.parametrize(
    ("panel_name", "overlay"),
    [
        ("game", "start_pause_button_icon"),
        ("game", "upgrade_plane_button_icon"),
        ("main_menu", "music_toggle_icon"),
    ],
)
def test_overlays_take_no_hand_themselves(game, panel_name, overlay):
    obj = game.panel_manager[panel_name][overlay]
    assert overlay in OVERLAYS
    pos = obj.rect.center
    # On its own, under another name, the object would count as a widget...
    assert is_over_widget({"something_else": obj}, pos)
    # ...but by its name it is an overlay: the button under it is what is clicked.
    assert not is_over_widget({overlay: obj}, pos)


def test_the_maxed_plane_upgrade_button_shows_no_hand(battle):
    panel = battle.panel_manager["game"]
    pos = panel["upgrade_plane_button"].rect.center
    assert state_at(battle, pos) == HAND
    panel["upgrade_plane_button"].set_state(MAXED)  # bought: clicks are ignored
    assert state_at(battle, pos) == POINTER


@pytest.fixture
def battle(game):
    game._start_new_game()
    return game


MAP_SPOT = (400, 300)  # bare map in a new battle


def tower_under(game, pos):
    """A missile tower on the tile under screen position `pos`."""
    row, col = game.tower_controller.tile_at(pos)
    tower = TowerFactory.create(
        2, row, col, game.tower_config, game.assets, game.audio, 3008
    )
    game.towers.append(tower)
    return tower


def test_a_hud_button_in_a_battle_shows_the_hand(battle):
    assert state_at(battle, center(battle, "buy_tower_1")) == HAND


def test_bare_map_shows_the_pointer(battle):
    assert state_at(battle, MAP_SPOT) == POINTER


def test_placing_a_tower_shows_the_crosshair_on_the_map_only(battle):
    battle.tower_controller.buying_tower_type = 1
    assert state_at(battle, MAP_SPOT) == CROSSHAIR
    assert state_at(battle, center(battle, "buy_tower_1")) == HAND  # a button


def test_cancelling_the_placement_brings_the_pointer_back(battle):
    battle.tower_controller.buying_tower_type = 1
    assert state_at(battle, MAP_SPOT) == CROSSHAIR
    battle.tower_controller.cancel()
    assert state_at(battle, MAP_SPOT) == POINTER


def test_a_tower_to_select_shows_the_hand(battle):
    tower_under(battle, MAP_SPOT)
    assert state_at(battle, MAP_SPOT) == HAND
    # ...but while placing, a click places a tower rather than selecting it
    battle.tower_controller.buying_tower_type = 1
    assert state_at(battle, MAP_SPOT) == CROSSHAIR


def test_an_enemy_on_a_tower_gets_the_click_so_no_hand(battle):
    tower = tower_under(battle, MAP_SPOT)
    enemy = Enemy(
        1, 1, level=1, waypoints=battle.tilemap.waypoints, assets=battle.assets
    )
    world = battle.camera.screen_to_world(MAP_SPOT)
    enemy.position = Vector2(world)
    enemy.rect.center = enemy.position
    battle.enemies.append(enemy)
    assert battle.tower_controller.get_clicked_tower() is None  # (cursor not updated)
    assert state_at(battle, MAP_SPOT) == POINTER  # a click selects the enemy
    assert battle.tower_controller.get_clicked_tower() is tower
    battle.enemies.clear()
    assert state_at(battle, MAP_SPOT) == HAND


def test_the_selected_towers_sell_button_shows_the_hand(battle):
    tower = tower_under(battle, MAP_SPOT)
    battle.game_state.selected_tower = tower
    sell = TowerActionButtons.sell_rect(tower, battle.camera).center
    assert state_at(battle, sell) == HAND
    assert battle.tower_controller.get_clicked_tower() is not tower  # not its tile


def test_a_hidden_hud_has_no_hand_over_its_resting_buttons(battle):
    pos = center(battle, "buy_tower_1")
    assert state_at(battle, pos) == HAND
    battle.hud_slide.toggle()  # Tab
    assert state_at(battle, pos) == POINTER


def test_a_popup_takes_the_hand_and_hides_what_is_behind_it(battle):
    behind = center(battle, "buy_tower_1")
    battle._open_pause_menu()
    assert state_at(battle, behind) == POINTER
    assert state_at(battle, center(battle, "pause_back")) == HAND
    # placing a tower does not bring the crosshair back behind the menu
    battle.tower_controller.buying_tower_type = 1
    assert state_at(battle, (20, 500)) == POINTER
