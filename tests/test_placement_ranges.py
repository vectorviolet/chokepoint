"""Show tower ranges while placing (#225, #226) in a real Game() (saves in a
temporary directory): picking a tower to buy always deselects the selected
tower; with the GAME tab setting on, the ground towers' ranges show as one
merged area (under all towers, planes left out) while a tower is being
placed. The area's pixels are tested in test_range_area.py."""

import pygame
import pytest

from app.game import Game
from gameplay.towers import TowerFactory

KEY = "show_tower_ranges_while_placing"
OLD_KEY = "keep_selection_while_buying"


@pytest.fixture
def make_game(monkeypatch, fake_ticks):
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))

    def make() -> Game:
        g = Game()
        g._start_new_game()
        return g

    return make


@pytest.fixture
def game(make_game):
    return make_game()


@pytest.fixture
def events(monkeypatch, game):
    """What a frame draws, in order: ("area", [towers]) for the merged range
    area and ("tower", tower) for each ground tower."""
    log: list[tuple[str, object]] = []
    from gameplay.towers import ground_tower

    original_area = game.range_area.draw

    def draw_area(surface, camera, towers):
        log.append(("area", list(towers)))
        original_area(surface, camera, towers)

    monkeypatch.setattr(game.range_area, "draw", draw_area)
    original = ground_tower.GroundTower.draw

    def draw(self, game_state, camera, surface):
        log.append(("tower", self))
        original(self, game_state, camera, surface)

    monkeypatch.setattr(ground_tower.GroundTower, "draw", draw)
    return log


def add_tower(game, tower_type, row, col):
    tower = TowerFactory.create(
        tower_type,
        row,
        col,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
    )
    game.towers.append(tower)
    game.tower_controller.tower_positions.add((row, col))
    return tower


def select_a_tower(game):
    tower = add_tower(game, 1, 5, 5)
    game.game_state.selected_tower = tower
    game.tower_info.show(tower)
    return tower


def click_buy_button(game, tower_type):
    button = game.panel_manager["game"][f"buy_tower_{tower_type}"]
    game.mouse.position = button.rect.center
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=button.rect.center))


def click(game, pos, button=1):
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=button, pos=pos))


def press(game, k):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k))


def free_tile_pos(game):
    """The screen position of a build tile that no HUD object covers."""
    grid = game.tilemap.buildable_grid
    for row, cells in enumerate(grid):
        for col, buildable in enumerate(cells):
            if not buildable or (row, col) in game.tower_controller.tower_positions:
                continue
            pos = tuple(
                int(v)
                for v in game.camera.world_to_screen((col * 64 + 32, row * 64 + 32))
            )
            if game.game_area.collidepoint(
                pos
            ) and not game.tower_controller._is_over_ui(pos):
                return pos
    raise AssertionError("no free tile")


def draw_frame(game):
    game._draw_battle(game.window, game.camera)


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("how", ["click", "key"])
def test_picking_a_tower_deselects_and_closes_the_info_panel(game, how, on):
    select_a_tower(game)
    game.set_toggle(KEY, on)

    if how == "click":
        click_buy_button(game, 2)
    else:
        press(game, pygame.K_2)

    assert game.tower_controller.buying_tower_type == 2
    assert game.game_state.selected_tower is None
    assert game._selected_tower() is None
    game.update()
    assert not game.tower_info.is_open


def test_a_refused_pick_keeps_the_selection(game):
    tower = select_a_tower(game)
    game.game_state.decrease_money(game.game_state.money)  # can't afford anything

    press(game, pygame.K_1)

    assert game.tower_controller.buying_tower_type == 0
    assert game.game_state.selected_tower is tower


# ── the rings ────────────────────────────────────────────────────────────────


def areas_in(events):
    return [towers for kind, towers in events if kind == "area"]


# ── the area ─────────────────────────────────────────────────────────────────


def test_it_is_off_by_default(game):
    assert game.toggles[KEY] is False


def test_off_no_area_is_drawn_while_placing(game, events):
    add_tower(game, 1, 5, 5)
    press(game, pygame.K_1)

    draw_frame(game)

    assert areas_in(events) == []


def test_on_the_area_covers_every_ground_tower_while_placing(game, events):
    towers = [add_tower(game, 1, 5, 5), add_tower(game, 2, 6, 6)]
    towers.append(add_tower(game, 3, 7, 7))
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    draw_frame(game)

    assert areas_in(events) == [towers]


def test_on_but_not_placing_draws_no_area(game, events):
    add_tower(game, 1, 5, 5)
    game.set_toggle(KEY, True)

    draw_frame(game)

    assert areas_in(events) == []


def test_the_area_is_drawn_before_every_tower(game, events):
    for i in range(3):
        add_tower(game, 1 + i, 5 + i, 5 + i)
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    draw_frame(game)

    assert [kind for kind, _ in events] == ["area"] + ["tower"] * 3


def test_a_plane_is_left_out_of_the_area(game, events):
    plane = add_tower(game, 4, 5, 5)
    assert plane.is_flying
    ground = add_tower(game, 1, 6, 6)
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    draw_frame(game)

    assert areas_in(events) == [[ground]]


def test_a_destroyed_tower_is_left_out_of_the_area(game, events):
    alive = add_tower(game, 1, 5, 5)
    dead = add_tower(game, 2, 6, 6)
    dead.hp = 0
    assert dead.is_destroyed()
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    draw_frame(game)

    assert areas_in(events) == [[alive]]


def test_a_tower_removed_while_placing_leaves_the_area_at_once(game):
    add_tower(game, 1, 5, 5)
    sold = add_tower(game, 2, 6, 6)
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)
    draw_frame(game)
    assert game.range_area.rebuilds == 1

    game.towers.remove(sold)
    draw_frame(game)
    draw_frame(game)

    assert game.range_area.rebuilds == 2


def test_a_tower_bought_while_placing_joins_the_area_at_once(game, events):
    first = add_tower(game, 1, 5, 5)
    game.keep_placing = True
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)
    draw_frame(game)

    click(game, free_tile_pos(game))
    events.clear()
    draw_frame(game)

    (area_towers,) = areas_in(events)
    assert first in area_towers and len(area_towers) == 2


def test_the_selected_towers_ring_outside_placement_is_unchanged(game, monkeypatch):
    tower = add_tower(game, 3, 5, 5)
    rings = []
    from gameplay.towers import base_tower

    monkeypatch.setattr(
        base_tower, "draw_range_ring", lambda surface, *args: rings.append(args)
    )
    game.game_state.selected_tower = tower
    game.set_toggle(KEY, True)

    draw_frame(game)

    assert len(rings) == 1
    assert game.range_area.rebuilds == 0  # no placement: no area


@pytest.mark.parametrize("how", ["purchase", "cancel"])
def test_the_area_goes_when_placement_ends(game, events, how):
    add_tower(game, 1, 5, 5)
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    if how == "purchase":
        click(game, free_tile_pos(game))
        assert len(game.towers) == 2
    else:
        click(game, (900, 500), button=3)
    assert game.tower_controller.buying_tower_type == 0
    events.clear()
    draw_frame(game)

    assert areas_in(events) == []


def test_the_area_stays_while_keep_placing_continues(game, events):
    add_tower(game, 1, 5, 5)
    game.keep_placing = True
    game.set_toggle(KEY, True)
    press(game, pygame.K_1)

    click(game, free_tile_pos(game))
    assert game.tower_controller.buying_tower_type == 1
    events.clear()
    draw_frame(game)

    (area_towers,) = areas_in(events)
    assert len(area_towers) == 2  # the new tower is in it too


def test_the_menu_demo_never_shows_the_area(game):
    game.set_toggle(KEY, True)
    assert game.menu_demo._show_placement_ranges() is False


def test_the_setting_is_saved_and_loaded(make_game):
    first = make_game()
    first.set_toggle(KEY, True)
    first._save_settings()

    second = make_game()

    assert second.toggles[KEY] is True


def test_reset_to_default_turns_it_off(game):
    game.set_toggle(KEY, True)

    game._reset_settings()

    assert game.toggles[KEY] is False
    assert game.settings_store.load()[KEY] is False


def test_an_old_settings_file_with_the_old_key_still_loads(make_game):
    first = make_game()
    first.settings_store.save({OLD_KEY: True, "keep_placing": True})

    second = make_game()

    assert second.toggles[KEY] is False  # the old value doesn't carry over
    assert OLD_KEY not in second.toggles
    assert second.keep_placing is True  # the rest of the file loaded
    second._save_settings()
    assert OLD_KEY not in second.settings_store.load()


def test_the_game_tab_row_flips_it(game):
    game._open_settings("main_menu")
    game._show_settings_tab("game")
    settings = game.panel_manager["settings"]
    assert settings[f"{KEY}_value_text"].text == "OFF"

    button = settings[f"{KEY}_next_button"]
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.mouse.position = button.rect.center
        game.handle_event(pygame.event.Event(kind, button=1, pos=button.rect.center))

    assert settings[f"{KEY}_value_text"].text == "ON"
    assert game.toggles[KEY] is True


# ── the ring cache holds every ring at the highest zoom ──────────────────────
