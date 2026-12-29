"""The area selection (#294): what is selected, what each action does and costs, and
the input, through real events on a real Game()."""

import pygame
import pytest
from area_game import CTRL, FIRST, LAST, make_player

from app.area_events import CLICK_MAX_MS
from app.select_all_key import FRESH_MS
from gameplay.area import BUY, CLEAR, REPAIR, SELL, UPGRADE, WHOLE_MAP, Area
from gameplay.bulk import cheapest_first


@pytest.fixture
def player(monkeypatch, fake_ticks):
    return make_player(monkeypatch, fake_ticks)


@pytest.fixture
def game(player):
    return player.game


@pytest.fixture
def paid(game):
    """Every payment, one entry each."""
    payments = []
    game.game_state.add_spend_listener(payments.append)
    return payments


def contents(player, area=None):
    return player.game.area_rules.contents(area or player.area)


# ── the rules ────────────────────────────────────────────────────────────────


def test_an_offer_takes_the_cheapest_first_as_far_as_the_money_goes():
    offer = cheapest_first([50, 20, 30, 20], lambda price: price, 75)
    assert offer.targets == (20, 20, 30, 50)
    assert (offer.count, offer.price, offer.full_price) == (3, 70, 120)
    assert offer.is_partial and not offer.is_refused
    broke = cheapest_first([50, 20], lambda price: price, 19)
    assert broke.is_refused and broke.cheapest == 20
    assert not cheapest_first([], lambda price: price, 5).targets


@pytest.mark.parametrize(
    "area, tiles",
    [
        (Area((1, 1), (2, 2)), [(1, 1), (1, 2), (2, 1), (2, 2)]),
        (Area((2, 2), (1, 1)), [(2, 2), (2, 1), (1, 2), (1, 1)]),
        (Area((2, 1), (1, 2)), [(2, 1), (2, 2), (1, 1), (1, 2)]),
        (Area((3, 3), (3, 3)), [(3, 3)]),
    ],
)
def test_tiles_run_row_by_row_from_the_corner_where_the_drag_began(area, tiles):
    assert area.tiles() == tiles


def test_an_area_lists_towers_wrecks_obstacles_and_free_tiles(player, game):
    tower, wreck = player.add_tower(), player.add_tower(wreck=True)
    found = contents(player, Area(FIRST, LAST))
    assert found.towers == (tower,) and found.wrecks == (wreck,)
    assert found.obstacles and all(o.kind for o in found.obstacles)
    assert set(found.free) == set(player.free_tiles(999))
    one = contents(player, Area((tower.row, tower.col), (tower.row, tower.col)))
    assert one.towers == (tower,)
    assert not (one.wrecks or one.obstacles or one.free)


def test_a_plane_is_never_in_an_area(player, game):
    from pygame.math import Vector2

    game.towers.append(game._make_plane(Vector2(1500, 600), 0))
    assert contents(player, Area(FIRST, LAST)).towers == ()
    assert contents(player, WHOLE_MAP).is_empty


# ── the drag ─────────────────────────────────────────────────────────────────


def test_a_drag_selects_the_tiles_and_opens_the_menu(player, game):
    player.add_tower()
    player.start_box()
    assert game._area_view.label and player.area is None
    player.release(player.at(LAST))
    player.frame()
    assert player.area == Area(FIRST, LAST)
    assert set(player.menu()) == {UPGRADE, CLEAR, *BUY.values(), SELL}


def test_a_press_that_barely_moved_stays_a_click(player, game):
    tower = player.add_tower()
    x, y = player.at((tower.row, tower.col))
    player.press((x, y))
    player.move((x + 8, y + 8))
    player.frame(1000)
    player.release((x + 8, y + 8))
    assert game.game_state.selected_tower is tower and player.area is None


def test_a_quick_click_that_slid_stays_a_click(player, game):
    tower = player.add_tower()
    x, y = player.at((tower.row, tower.col))
    player.press((x - 20, y))
    player.move((x + 20, y))
    player.frame(CLICK_MAX_MS)
    player.release((x + 20, y))
    assert game.game_state.selected_tower is tower and player.area is None


def test_a_fast_long_drag_is_a_box_at_once(player):
    player.press(player.at(FIRST))
    player.release(player.at(LAST))
    assert player.area == Area(FIRST, LAST)


def test_a_box_ends_the_selection_before_it(player, game):
    tower = player.add_tower()
    player.click(player.at((tower.row, tower.col)))
    assert game.game_state.selected_tower is tower
    player.select()
    assert game.game_state.selected_tower is None and player.area is not None
    player.click(player.at((tower.row, tower.col)))
    assert player.area is None and game.game_state.selected_tower is tower


def test_a_press_on_the_hud_starts_no_box(player, game):
    player.start_box()
    player.release(player.at(LAST))
    player.frame()
    game.game_state.selected_area = None
    player.press(game.panel_manager["game"]["control_panel_bg"].rect.center)
    player.move(player.at(LAST))
    player.frame(500)
    player.release(player.at(LAST))
    assert player.area is None


def test_a_box_let_go_over_the_hud_still_counts(player, game):
    player.press(player.at(FIRST))
    over = game.panel_manager["game"]["buy_tower_1"].rect.center
    player.move(over)
    player.release(over)
    assert player.area is not None and not game.tower_controller.is_construct_mode()


def test_a_box_stays_on_the_map(player, game):
    game.camera.center_on((0, 0))
    player.frame()
    player.press(player.at((3, 3)))
    player.release((0, 0))
    rows, cols = game.tower_controller.grid_size
    assert min(player.area.end) >= 0
    drag_end = game._map_tile((10**6, 10**6))
    assert drag_end == (rows - 1, cols - 1)


def test_an_area_with_nothing_in_it_selects_nothing(player, game):
    grid = game.tilemap.buildable_grid
    road = next(
        (r, c)
        for r in range(FIRST[0], LAST[0])
        for c in range(FIRST[1], LAST[1])
        if contents(player, Area((r, c), (r + 1, c + 1))).is_empty and not grid[r][c]
    )
    player.select(road, (road[0] + 1, road[1] + 1))
    assert player.area is None and player.menu() == {}


def right_click(player):
    player.press(player.at((9, 26)), 3)
    player.release(player.at((9, 26)), 3)


def open_menu(player):
    player.game._open_pause_menu()
    player.frame()
    player.game._close_pause_menu()


def other_page(player):
    player.game.panel_manager.current_panel = "main_menu"
    player.frame()
    player.game.panel_manager.current_panel = "game"


def lose_focus(player):
    player.game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    player.game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))


def lose_the_release(player):
    player.buttons.clear()
    player.move(player.at((9, 26)))


@pytest.mark.parametrize(
    "interrupt", [right_click, open_menu, other_page, lose_focus, lose_the_release]
)
@pytest.mark.parametrize("filling", [False, True])
def test_an_interrupted_box_does_nothing(player, game, interrupt, filling):
    tower = player.add_tower()
    if filling:
        player.tap(pygame.K_1)
    player.start_box()
    interrupt(player)
    player.frame()
    assert game._area_view is None
    money, end = game.game_state.money, player.at((tower.row, tower.col))
    player.move(end)
    player.release(end)
    player.frame()
    assert player.area is None and game.game_state.selected_tower is None
    assert game.game_state.money == money and game.towers == [tower]
    # and the next one works
    player.buttons.clear()
    game.tower_controller.cancel()
    player.select()
    assert player.area is not None


def test_a_right_drag_pans_the_map_under_a_box(player, game):
    player.start_box()
    before = game.camera.screen_to_world((0, 0))
    player.press(player.at((9, 26)), 3)
    player.move((300, 200))
    player.frame(500)
    player.release((300, 200), 3)
    assert game.camera.screen_to_world((0, 0)) != before
    assert game._live_box is not None


def test_a_plain_click_still_places_a_picked_tower(player, game):
    player.tap(pygame.K_1)
    [tile] = player.free_tiles(1)
    player.click(player.at(tile))
    assert [(t.row, t.col) for t in game.towers] == [tile]


# ── filling with a picked tower ──────────────────────────────────────────────


def test_a_picked_tower_fills_the_box_without_the_menu(player, game, paid):
    tiles = player.free_tiles(999)
    player.played.clear()
    player.tap(pygame.K_1)
    player.start_box()
    assert game._area_view.offer.count == len(tiles)
    player.release(player.at(LAST))
    player.frame()
    assert {(t.row, t.col) for t in game.towers} == set(tiles)
    assert paid == [100 * len(tiles)] and len(player.played) == 1
    assert player.area is None and not game.tower_controller.is_construct_mode()


def test_a_fill_the_money_ends_goes_row_by_row_from_the_start_corner(player, game):
    player.set_money(350)
    player.tap(pygame.K_1)
    player.start_box(LAST, FIRST)
    player.release(player.at(FIRST))
    expected = sorted(player.game.towers, key=lambda t: (-t.row, -t.col))
    assert game.game_state.money == 50
    game.towers.clear()
    assert [(t.row, t.col) for t in expected] == player.free_tiles(999)[:-4:-1]


def test_a_fill_keeps_the_tower_with_keep_placing_on(player, game):
    game.keep_placing = True
    player.tap(pygame.K_1)
    player.start_box((6, 24), (6, 25))
    player.release(player.at((6, 25)))
    assert game.tower_controller.buying_tower_type == 1


def test_a_fill_where_nothing_is_free_keeps_the_tower_and_is_silent(player, game):
    obstacle = contents(player, Area(FIRST, LAST)).obstacles[0]
    rows, cols = game.tilemap.cells(obstacle)
    tile = (rows[0], cols[0])
    player.tap(pygame.K_1)
    player.played.clear()
    x, y = player.at(tile)
    player.press((x - 10, y))
    player.move((x + 10, y))
    player.frame(500)
    player.release((x + 10, y))
    assert game.tower_controller.buying_tower_type == 1
    assert player.played == [] and game.towers == []


# ── the actions ──────────────────────────────────────────────────────────────


def test_upgrade_all_is_one_level_one_payment_one_sound(player, game, paid):
    towers = [player.add_tower(2), player.add_tower(3), player.add_tower(1)]
    price = sum(t.upgrade_price for t in towers[:2])
    player.select()
    assert player.menu()[UPGRADE] == "2 towers, one level each"
    player.played.clear()
    player.choose(UPGRADE)
    assert [t.level for t in towers] == [2, 2, 1]
    assert paid == [price] and len(player.played) == 1
    assert player.area is not None  # it stays, for the next level
    player.choose(UPGRADE)
    assert [t.level for t in towers] == [3, 2, 1]  # the cannon has two levels


def test_an_upgrade_the_money_covers_in_part(player, game):
    towers = [player.add_tower(3), player.add_tower(2), player.add_tower(2)]
    cheap = towers[1].upgrade_price
    assert cheap < towers[0].upgrade_price
    player.set_money(cheap * 2 + 1)
    player.select()
    text = player.text(UPGRADE)
    assert text.detail == "2 of 3 towers" and text.price == f"{cheap * 2} $"
    assert text.is_partial and str(cheap * 2 + towers[0].upgrade_price) in text.total
    player.choose(UPGRADE)
    assert [t.level for t in towers] == [1, 2, 2]
    assert game.game_state.money == 1


def test_an_action_without_money_is_gray_and_refused(player, game, paid):
    tower = player.add_tower()
    player.set_money(5)
    player.select()
    text = player.text(UPGRADE)
    assert text.is_refused and text.price == f"{tower.upgrade_price} $"
    for act in (lambda: player.choose(UPGRADE), lambda: player.tap(pygame.K_e)):
        player.played.clear()
        act()
        assert player.played == [str(game.assets.sound_path("denied"))]
    assert tower.level == 1 and paid == []


def test_clear_all_bakes_the_map_once_and_frees_the_tiles(player, game, paid):
    player.select()
    before = contents(player)
    baked = []
    original = game.tilemap.clear
    game.tilemap.clear = lambda *obstacles: (baked.append(1), original(*obstacles))
    player.played.clear()
    player.choose(CLEAR)
    after = contents(player)
    assert after.obstacles == () and CLEAR not in player.menu()
    assert len(after.free) > len(before.free)
    assert len(baked) == len(paid) == len(player.played) == 1


def test_buy_on_every_free_tile(player, game, paid):
    player.select()
    count = len(contents(player).free)
    player.played.clear()
    player.choose(BUY[2])
    assert [t.tower_type for t in game.towers] == [2] * count
    assert paid == [160 * count] and len(player.played) == 1
    assert not set(BUY.values()) & set(player.menu())
    player.move((900, 2))  # until then nothing new comes under the pointer
    player.frame()
    assert UPGRADE in player.menu()
    assert player.menu()[SELL] == f"{count} towers"


def test_repair_all_and_the_hud_button_mean_the_selected_wrecks(player, game):
    outside = player.add_tower(wreck=True)
    inside = player.add_tower(wreck=True)
    hud = game.panel_manager["game"]
    assert str(2 * inside.repair_price) in hud["repair_all_price_text"].text
    tile = (inside.row, inside.col)
    game.game_state.selected_area = Area(tile, tile)
    player.frame()
    assert hud["repair_all_price_text"].text == f"{inside.repair_price} $"
    player.tap(pygame.K_r)
    assert not inside.is_destroyed() and outside.is_destroyed()
    player.frame()
    assert REPAIR not in player.menu()
    player.click(player.at((5, 21)), 3)  # nothing selected: every wreck again
    player.tap(pygame.K_r)
    assert not outside.is_destroyed()


def test_the_repair_button_in_the_menu(player):
    wreck = player.add_tower(wreck=True)
    player.select()
    assert player.menu()[REPAIR] == "1 wreck"
    player.choose(REPAIR)
    assert not wreck.is_destroyed()


def test_a_tower_that_changes_meanwhile_is_followed(player, game):
    tower = player.add_tower()
    player.select()
    assert SELL in player.menu() and REPAIR not in player.menu()
    tower.hp = 0
    player.frame()
    assert player.menu()[SELL] == "1 wreck" and UPGRADE not in player.menu()
    game.towers.remove(tower)
    player.frame()
    assert SELL not in player.menu()


def test_the_whole_map_selection_ends_with_its_last_tower(player, game):
    player.add_tower()
    player.ctrl_a()
    assert player.area is WHOLE_MAP
    game.towers.clear()
    player.frame()
    assert player.area is None and player.menu() == {}


def test_no_button_changes_places_under_the_pointer(player):
    wreck = player.add_tower(wreck=True)
    player.add_tower()
    player.select()
    clear = player.game.area_menu.buttons[CLEAR].rect.copy()
    player.move(clear.center)
    wreck.repair()
    player.frame()
    assert REPAIR not in player.menu()
    assert player.game.area_menu.buttons[CLEAR].rect == clear
    player.move((900, 2))
    player.frame()
    assert player.game.area_menu.buttons[CLEAR].rect.y < clear.y


def test_the_menu_takes_the_clicks_on_it(player, game):
    player.add_tower()
    player.select()
    area = player.area
    background = game.panel_manager["game"]["area_menu_bg"].rect
    player.click((background.left + 3, background.top + 3))
    assert player.area is area


def test_a_press_on_a_button_released_elsewhere_does_nothing(player):
    tower = player.add_tower()
    player.select()
    player.press(player.game.area_menu.buttons[UPGRADE].rect.center)
    player.release((900, 2))
    assert tower.level == 1


def test_a_right_click_ends_the_selection(player):
    player.select()
    player.click(player.at((9, 26)), 3)
    assert player.area is None and player.menu() == {}


def test_a_new_run_starts_with_nothing_selected(player, game):
    player.add_tower()
    player.select()
    player.tap(pygame.K_x)
    game._start_new_game()
    assert player.area is None and not game.sell_question.is_open


def test_the_selection_is_not_saved(player, game):
    player.select()
    assert "area" not in str(game.game_state.to_save())


# ── sell all ─────────────────────────────────────────────────────────────────


@pytest.fixture
def asked(player, game):
    towers = [player.add_tower(), player.add_tower(wreck=True)]
    player.select()
    game._set_started(True)
    player.tap(pygame.K_x)
    return towers


def test_sell_all_asks_first_with_cancel_focused(player, game, asked):
    assert game.sell_question.is_open and game._any_popup_open()
    panel = game.panel_manager["game"]
    assert panel["sell_all_cancel"].focused and not panel["sell_all_confirm"].focused
    info = panel["sell_all_info_text"].text
    assert info == "1 tower and 1 wreck in the area will be gone."
    assert not game.game_state.is_started
    player.tap(pygame.K_RETURN)
    assert not game.sell_question.is_open
    assert game.towers and game.game_state.is_started  # as it was


def test_escape_answers_no(player, game, asked):
    game.on_exit_request()
    assert not game.sell_question.is_open and not game.pause_panel.is_open
    assert game.towers and player.area is not None


def test_yes_sells_all_in_one_go(player, game, asked):
    refund = sum(t.sell_price for t in asked)
    money = game.game_state.money
    yes = game.panel_manager["game"]["sell_all_confirm"].rect.center
    player.move(yes)  # a move to another button has a sound of its own
    player.played.clear()
    player.click(yes)
    assert game.towers == [] and game.game_state.money == money + refund
    assert len(player.played) == 1
    assert SELL not in player.menu()  # the tiles are free now
    assert len(contents(player).free) == len(player.free_tiles(999))


def test_nothing_is_lit_or_clicked_behind_the_question(player, game, asked):
    button = game.area_menu.buttons[UPGRADE]
    player.move(button.rect.center)
    player.frame()
    assert not button.highlighted and game.area_menu.pointed is None
    player.click(button.rect.center)
    assert asked[0].level == 1


def test_shots_of_sold_towers_carry_on(player, game, monkeypatch):
    towers = [player.add_tower(), player.add_tower()]
    told = []
    monkeypatch.setattr(
        game.tower_controller, "_on_tower_sold", lambda t, i: told.append(t)
    )
    game.tower_controller.sell_towers(towers)
    assert told == towers


# ── Ctrl+A ───────────────────────────────────────────────────────────────────


@pytest.fixture
def keys(monkeypatch):
    """What pygame.key.get_pressed() reports."""
    held: set[int] = set()

    class Keys:
        def __getitem__(self, key):
            return key in held

    monkeypatch.setattr(pygame.key, "get_pressed", Keys)
    return held


def view(game):
    return tuple(game.camera.screen_to_world((0, 0)))


def test_ctrl_a_selects_every_tower_and_wreck_only(player, game):
    player.add_tower()
    player.add_tower(wreck=True)
    game.camera.center_on((0, 0))
    player.ctrl_a()
    found = contents(player)
    assert (len(found.towers), len(found.wrecks)) == (1, 1)
    assert set(player.menu()) == {UPGRADE, REPAIR, SELL}


def test_the_a_of_ctrl_a_never_scrolls(player, game, keys):
    player.add_tower()
    before = view(game)
    keys.update({pygame.K_LCTRL, pygame.K_a})
    player.key(pygame.K_LCTRL, CTRL)
    player.key(pygame.K_a, CTRL)
    player.frame(100)
    keys.discard(pygame.K_LCTRL)  # Ctrl let go first
    player.key_up(pygame.K_LCTRL)
    player.frame(100)
    assert view(game) == before
    keys.clear()
    player.key_up(pygame.K_a)
    keys.add(pygame.K_a)
    player.key(pygame.K_a)
    player.frame(100)
    assert view(game) != before


def test_a_lost_release_of_a_doesnt_block_the_next_one(player, game, keys):
    player.add_tower()
    keys.add(pygame.K_a)
    player.key(pygame.K_LCTRL, CTRL)
    player.key(pygame.K_a, CTRL)
    keys.clear()
    player.frame(20)
    before = view(game)
    keys.add(pygame.K_a)
    player.frame(100)
    assert view(game) != before


@pytest.mark.parametrize("seen", ["never", "long ago", "before a lost focus"])
def test_a_stuck_ctrl_neither_selects_nor_stops_a_scrolling(player, game, keys, seen):
    """#254: SDL can go on reporting a Ctrl whose key-up never came."""
    player.add_tower()
    if seen != "never":
        player.key(pygame.K_LCTRL, CTRL)
    if seen == "long ago":
        player.frame(FRESH_MS + 1)
    if seen == "before a lost focus":
        lose_focus(player)
    before = view(game)
    keys.update({pygame.K_LCTRL, pygame.K_a})
    player.key(pygame.K_a, CTRL)
    player.frame(100)
    assert player.area is None and view(game) != before


def test_ctrl_a_without_towers_does_nothing(player, game, keys):
    before = view(game)
    keys.add(pygame.K_a)
    player.ctrl_a()
    assert player.area is None and view(game) == before


def test_ctrl_a_drops_the_picked_tower_and_ends_a_box(player, game):
    player.add_tower()
    player.tap(pygame.K_1)
    player.start_box()
    player.ctrl_a()
    assert player.area is WHOLE_MAP and not game.tower_controller.is_construct_mode()
    player.release(player.at(LAST))
    assert player.area is WHOLE_MAP and len(game.towers) == 1


def test_alt_gr_a_is_not_ctrl_a(player):
    player.add_tower()
    player.key(pygame.K_LCTRL, CTRL)
    player.key(pygame.K_a, CTRL | pygame.KMOD_RALT)
    assert player.area is None
