"""Paying to clear map obstacles (#20), through real events on a real Game()."""

import json
import logging
from functools import partial

import pygame
import pytest
from pygame.math import Vector2
from pygamine import SaveStore

import app.game
from app import ui_steps
from app.game import Game
from gameplay.combat.enemy_factory import create_enemy
from gameplay.towers import TowerFactory
from ui.game_cursor import CROSSHAIR, HAND, POINTER
from ui.hud_slide import SLIDE_MS
from ui.obstacle_info import CLEAR_BUTTON, OBSTACLE_INFO_OBJECTS
from util.config_loader import load_obstacle_kinds
from util.constants import TILE_SIZE

RED_PRICE = (200, 40, 40, 255)
WHITE_PRICE = (255, 255, 255, 255)


@pytest.fixture
def new_game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])

    def make():
        g = Game()
        g.test_mouse = mouse
        g.played = []
        monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
        monkeypatch.setattr(g.place_sell_feedback, "_play_sfx", g.played.append)
        return g

    return make


@pytest.fixture
def game(new_game):
    g = new_game()
    g._start_new_game()
    set_money(g, 1000)
    g._snap_money()
    return g


def set_money(game, money):
    gs = game.game_state
    gs.increase_money(money - gs.money)


def settle(game):
    game._update_game(SLIDE_MS + 50)


def event(game, kind, pos, button=1):
    game.test_mouse["pos"] = pos
    game._update_game(0)
    game.handle_event(pygame.event.Event(kind, button=button, pos=pos))


def click(game, pos, button=1):
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        event(game, kind, pos, button)


def press_key(game, key):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))


def obj(game, name):
    return game.panel_manager["game"][name]


def of_kind(game, kind, index=0):
    found = [o for o in game.tilemap.obstacles if o.kind and o.kind.name == kind]
    return found[index]


def cell(game, obstacle):
    rows, cols = game.tilemap.cells(obstacle)
    return rows[0], cols[0]


def look_at(game, obstacle):
    """Centers the camera on `obstacle` and returns its place on the screen."""
    game.camera.center_on(Vector2(obstacle.bounds.center))
    p = game.camera.world_to_screen(obstacle.bounds.center)
    return (int(p.x), int(p.y))


def select(game, kind="bush", index=0):
    obstacle = of_kind(game, kind, index)
    click(game, look_at(game, obstacle))
    settle(game)
    return obstacle


def clear_click(game):
    click(game, obj(game, CLEAR_BUTTON).rect.center)


def cursor_at(game, pos):
    game.test_mouse["pos"] = pos
    game._update_game(0)
    states = []
    game.mouse.set_cursor_state = states.append
    game._update_cursor()
    return states[-1]


def sound(game, key):
    return str(game.assets.sound_path(key))


def tower_on(game, row, col, tower_type=2):
    tower = TowerFactory.create(
        tower_type,
        row,
        col,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
    )
    game.towers.insert(0, tower)
    return tower


# ── the map ──────────────────────────────────────────────────────────────────


def test_every_obstacle_of_the_map_has_a_kind_and_a_price(game):
    obstacles = game.tilemap.obstacles
    assert len(obstacles) == 63
    assert len({o.id for o in obstacles}) == 63
    prices = {(o.kind.name, o.kind.price) for o in obstacles}
    assert prices == {("bush", 50), ("plant", 50), ("rock", 100)}


def test_the_prices_are_read_from_the_config():
    kinds = load_obstacle_kinds()
    assert sorted(kinds) == list(range(131, 139))
    assert kinds[131].price == 50 and kinds[136].price == 100


# ── selecting ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "kind, name, price", [("bush", "Bush", "50 $"), ("rock", "Rock", "100 $")]
)
def test_a_click_opens_the_panel_with_name_and_price(game, kind, name, price):
    obstacle = select(game, kind)
    assert game.game_state.selected_obstacle is obstacle
    for object_name in OBSTACLE_INFO_OBJECTS:
        assert obj(game, object_name).active and obj(game, object_name).visible
    assert obj(game, "obstacle_info_title_text").text == name
    assert obj(game, "obstacle_info_clear_price").text == price
    assert obj(game, "obstacle_info_clear_price").color == WHITE_PRICE
    assert not game.tower_info.is_open


def test_the_outline_is_drawn_on_the_selected_tile(game):
    obstacle = of_kind(game, "bush")
    pos = look_at(game, obstacle)
    surface = pygame.Surface(game.size, pygame.SRCALPHA)
    game.obstacle_info.draw_outline(surface, game.camera)
    assert surface.get_bounding_rect().size == (0, 0)
    click(game, pos)
    surface = pygame.Surface(game.size, pygame.SRCALPHA)
    game.obstacle_info.draw_outline(surface, game.camera)
    drawn = surface.get_bounding_rect()
    assert drawn.size == (TILE_SIZE, TILE_SIZE) and drawn.collidepoint(pos)


@pytest.mark.parametrize("how", ["again", "elsewhere", "right"])
def test_the_selection_is_dropped(game, how):
    obstacle = select(game)
    pos = look_at(game, obstacle)
    if how == "again":
        click(game, pos)
    elif how == "right":
        click(game, pos, button=3)
    else:
        row, col = cell(game, obstacle)
        assert game.tilemap.clearable_at(row, col + 3) is None
        click(game, (pos[0] + 3 * TILE_SIZE, pos[1]))
    settle(game)
    assert game.game_state.selected_obstacle is None
    assert not obj(game, "obstacle_info_bg").active


def test_a_click_on_another_obstacle_moves_the_selection(game):
    select(game, "bush")
    rock = select(game, "rock")
    assert game.game_state.selected_obstacle is rock
    assert obj(game, "obstacle_info_title_text").text == "Rock"


def test_an_obstacle_without_a_kind_cannot_be_selected(game):
    bush = of_kind(game, "bush")
    bare = type(bush)(None, bush.bounds, 999)
    game.tilemap.obstacles = [bare]
    pos = look_at(game, bare)
    click(game, pos)
    assert game.game_state.selected_obstacle is None
    assert cursor_at(game, pos) == POINTER


@pytest.mark.parametrize("what", ["plane", "enemy", "tower"])
def test_what_stands_over_an_obstacle_wins_the_click(game, what):
    obstacle = of_kind(game, "bush")
    pos = look_at(game, obstacle)
    center = Vector2(obstacle.bounds.center)
    if what == "enemy":
        thing = create_enemy(1, 2, 1, [center, center + (64, 0)], game.assets)
        game.enemies.append(thing)
    else:
        thing = tower_on(game, *cell(game, obstacle), 4 if what == "plane" else 2)
        if what == "plane":
            thing.position.update(center)
            thing.rect.center = (round(center.x), round(center.y))
    assert game.tower_controller.object_at(pos) is thing
    click(game, pos)
    state = game.game_state
    assert (state.selected_enemy if what == "enemy" else state.selected_tower) is thing
    assert state.selected_obstacle is None


def test_only_one_thing_is_selected_at_a_time(game):
    obstacle = of_kind(game, "bush")
    row, col = cell(game, obstacle)
    tower = tower_on(game, row, col + 3)
    pos = look_at(game, obstacle)
    tower_pos = (pos[0] + 3 * TILE_SIZE, pos[1])
    click(game, tower_pos)
    assert game.game_state.selected_tower is tower
    click(game, pos)
    assert game.game_state.selected_tower is None
    assert game.game_state.selected_obstacle is obstacle
    click(game, tower_pos)
    assert game.game_state.selected_obstacle is None
    assert game.game_state.selected_tower is tower


def test_the_hand_shows_over_a_clearable_obstacle_and_its_button(game):
    obstacle = of_kind(game, "bush")
    assert cursor_at(game, look_at(game, obstacle)) == HAND
    select(game)
    set_money(game, 0)
    settle(game)
    assert cursor_at(game, obj(game, CLEAR_BUTTON).rect.center) == HAND


# ── clearing ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("running", [False, True])
def test_clearing_pays_frees_the_tile_and_closes_the_panel(game, running):
    game._set_started(running)
    obstacle = select(game)
    row, col = cell(game, obstacle)
    assert not game.tilemap.buildable_grid[row][col]
    game.played.clear()

    clear_click(game)

    assert game.game_state.money == 950
    assert obstacle not in game.tilemap.obstacles
    assert game.tilemap.buildable_grid[row][col]
    assert game.game_state.selected_obstacle is None
    assert not game.obstacle_info.obstacle
    assert not obj(game, CLEAR_BUTTON).active
    assert sound(game, "tower_placed") in game.played
    assert game.place_sell_feedback.dust


def test_clearing_reports_the_spend(game):
    spent = []
    game.game_state.add_spend_listener(spent.append)
    select(game, "rock")
    clear_click(game)
    assert spent == [100]


def test_an_unaffordable_clear_is_grayed_and_refused(game):
    set_money(game, 99)
    game._snap_money()
    obstacle = select(game, "rock")
    assert obj(game, CLEAR_BUTTON).state == "short"
    assert obj(game, "obstacle_info_clear_price").color == RED_PRICE
    game.played.clear()

    clear_click(game)

    assert game.game_state.money == 99
    assert obstacle in game.tilemap.obstacles
    assert game.game_state.selected_obstacle is obstacle
    assert game.played == [sound(game, "denied")]
    assert game.hud.is_flashing


def test_the_button_lights_under_the_mouse(game):
    select(game)
    button = obj(game, CLEAR_BUTTON)
    assert button.state is None
    game.test_mouse["pos"] = button.rect.center
    game._update_game(0)
    game.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=button.rect.center, rel=(0, 0), buttons=(0, 0, 0)
        )
    )
    game.update()
    assert button.state == "lit"


def test_a_release_without_a_press_on_the_button_does_nothing(game):
    obstacle = select(game)
    event(game, pygame.MOUSEBUTTONDOWN, (900, 100))
    event(game, pygame.MOUSEBUTTONUP, obj(game, CLEAR_BUTTON).rect.center)
    assert obstacle in game.tilemap.obstacles


def test_a_press_for_one_obstacle_does_not_clear_another(game):
    first = select(game, "bush")
    pos = obj(game, CLEAR_BUTTON).rect.center
    event(game, pygame.MOUSEBUTTONDOWN, pos)
    other = of_kind(game, "rock")
    game.game_state.selected_obstacle = other
    settle(game)
    event(game, pygame.MOUSEBUTTONUP, pos)
    assert first in game.tilemap.obstacles and other in game.tilemap.obstacles
    assert game.game_state.money == 1000


def test_tab_hides_the_panel_and_it_takes_no_click(game):
    obstacle = select(game)
    pos = obj(game, CLEAR_BUTTON).rect.center
    press_key(game, pygame.K_TAB)
    settle(game)
    assert not any(obj(game, name).visible for name in OBSTACLE_INFO_OBJECTS)
    assert not game.tower_controller.is_over_ui(pos)
    click(game, pos)
    assert obstacle in game.tilemap.obstacles


def test_placing_drops_the_selection_and_keeps_obstacles_blocked(game):
    obstacle = select(game)
    pos = look_at(game, obstacle)
    press_key(game, pygame.K_1)
    settle(game)
    assert game.game_state.selected_obstacle is None
    assert not obj(game, CLEAR_BUTTON).active
    assert cursor_at(game, pos) == CROSSHAIR
    assert not game.tower_controller.is_placeable(*cell(game, obstacle))

    click(game, pos)

    assert game.towers == []
    assert game.game_state.selected_obstacle is None
    assert obstacle in game.tilemap.obstacles


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_behind_a_popup_nothing_is_selected_or_cleared(game, popup):
    obstacle = select(game)
    button = obj(game, CLEAR_BUTTON).rect.center
    getattr(game, popup).open()
    click(game, button)
    assert obstacle in game.tilemap.obstacles
    game.game_state.selected_obstacle = None
    click(game, look_at(game, obstacle))
    assert game.game_state.selected_obstacle is None


def test_building_on_the_freed_tile_and_selling_leaves_it_free(game):
    obstacle = select(game)
    row, col = cell(game, obstacle)
    pos = look_at(game, obstacle)
    clear_click(game)
    press_key(game, pygame.K_1)
    click(game, pos)
    (tower,) = game.towers
    assert (tower.row, tower.col) == (row, col)

    click(game, pos)
    assert game.game_state.selected_tower is tower
    settle(game)
    click(game, obj(game, "tower_info_sell_button").rect.center)
    assert game.towers == []
    game._update_game(100)
    assert game.tilemap.buildable_grid[row][col]


@pytest.mark.parametrize("zoom", [0.5, 1.0, 1.7])
def test_the_drawn_map_loses_the_obstacle_at_any_zoom(game, zoom):
    game.camera.scale = zoom
    obstacle = of_kind(game, "rock")
    pos = look_at(game, obstacle)

    def map_picture():
        surface = pygame.Surface(game.size)
        game.tilemap.draw(surface, game.camera)
        side = int(TILE_SIZE * zoom / 2)
        return pygame.image.tobytes(
            surface.subsurface(
                pygame.Rect(0, 0, side, side).move(
                    pos[0] - side // 2, pos[1] - side // 2
                )
            ),
            "RGB",
        )

    before = map_picture()
    game.tilemap.clear(obstacle)
    after = map_picture()
    assert after != before
    baked = game.tilemap._scaled_surface
    map_picture()
    assert game.tilemap._scaled_surface is baked  # not baked again each frame


# ── new runs and the menu demo ───────────────────────────────────────────────


@pytest.mark.parametrize("how", ["new_game", "leave_first"])
def test_a_new_run_brings_every_obstacle_back(game, how):
    obstacle = select(game)
    clear_click(game)
    if how == "leave_first":
        game._leave_run_for_main_menu(save=False)
    game._start_new_game()
    assert obstacle in game.tilemap.obstacles
    assert len(game.tilemap.obstacles) == 63
    row, col = cell(game, obstacle)
    assert not game.tilemap.buildable_grid[row][col]


def test_the_menu_demo_keeps_every_obstacle(game):
    demo = game.menu_demo.tilemap
    assert demo is not game.tilemap
    assert demo.pre_render() is game.tilemap.pre_render()  # one baked map
    obstacle = select(game)
    clear_click(game)
    assert len(demo.obstacles) == 63
    row, col = cell(game, obstacle)
    assert not demo.buildable_grid[row][col]
    assert demo.pre_render() is not game.tilemap.pre_render()


# ── saves ────────────────────────────────────────────────────────────────────


def saved(game):
    game._save_game()
    return json.loads(game.save_store.path.read_text(encoding="utf-8"))


def load_data(game, data):
    game.save_store.path.parent.mkdir(parents=True, exist_ok=True)
    game.save_store.path.write_text(json.dumps(data), encoding="utf-8")
    game._load_game()


def test_a_save_has_the_key_only_once_something_is_cleared(game):
    assert "cleared_obstacles" not in saved(game)
    obstacle = select(game)
    clear_click(game)
    data = saved(game)
    assert data["cleared_obstacles"] == [obstacle.id]
    assert list(data)[-2:] == ["cleared_obstacles", "saved_at"]


def test_a_cleared_save_keeps_the_tower_on_the_cleared_tile(game, new_game):
    obstacle = select(game)
    row, col = cell(game, obstacle)
    clear_click(game)
    tower_on(game, row, col)
    data = saved(game)

    loaded = new_game()
    load_data(loaded, data)

    assert [(t.row, t.col) for t in loaded.towers] == [(row, col)]
    assert loaded.game_state.money == 950  # nothing refunded
    assert loaded.tilemap.cleared_to_save() == [obstacle.id]
    assert loaded.tilemap.buildable_grid[row][col]
    assert len(loaded.menu_demo.tilemap.obstacles) == 63


def test_loading_an_old_save_brings_the_obstacles_back(game):
    old = saved(game)
    select(game)
    clear_click(game)
    load_data(game, old)
    assert len(game.tilemap.obstacles) == 63


@pytest.mark.parametrize("entry", [99999, "12", None, True, 1.5, [3]])
def test_a_broken_entry_is_skipped_with_a_warning(game, caplog, entry):
    good = of_kind(game, "bush").id
    data = saved(game)
    data["cleared_obstacles"] = [entry, good]
    with caplog.at_level(logging.WARNING):
        load_data(game, data)
    assert game.tilemap.cleared_to_save() == [good]
    assert "Skipped a saved cleared obstacle" in caplog.text


@pytest.mark.parametrize("broken", [7, "abc", {"id": 1}])
def test_a_broken_key_is_ignored_with_a_warning(game, caplog, broken):
    data = saved(game)
    data["cleared_obstacles"] = broken
    with caplog.at_level(logging.WARNING):
        load_data(game, data)
    assert game.tilemap.cleared_to_save() == []
    assert "not a list" in caplog.text


# ── layout ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_panel_fits_in_both_languages_at_every_size_and_step(game, language, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)
    game.set_language(language)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        for kind in ("bush", "plant", "rock"):
            game.obstacle_info.show(of_kind(game, kind))
            bg = obj(game, "obstacle_info_bg").rect
            button = obj(game, CLEAR_BUTTON).rect
            label = obj(game, "obstacle_info_clear_label").rect
            price = obj(game, "obstacle_info_clear_price").rect
            assert bg.contains(obj(game, "obstacle_info_title_text").rect)
            assert bg.contains(button)
            assert button.contains(label) and button.contains(price), (step, kind)
            assert label.right < price.left, (step, kind)


def test_the_texts_follow_the_language(game):
    select(game)
    game.set_language("tr")
    assert obj(game, "obstacle_info_title_text").text == "Çalı"
    assert obj(game, "obstacle_info_clear_label").text == "Temizle"
