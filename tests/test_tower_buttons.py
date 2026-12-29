"""The selected tower's upgrade/repair and sell buttons, at the bottom of the tower
info panel, through real events on a real Game()."""

from functools import partial

import pygame
import pytest
from pygame.math import Vector2
from pygamine import SaveStore
from pygamine.app.application import COMMON_RESOLUTIONS

import app.game
from app import ui_steps
from app.game import Game
from gameplay.towers import BaseTower, TowerFactory
from ui.game_cursor import HAND, POINTER
from ui.hud_slide import SLIDE_MS
from ui.tower_info import (
    ACTION_OBJECTS,
    HOVER_LIFT,
    SELL_BUTTON,
    UPGRADE_BUTTON,
)

GREEN_PRICE = (255, 255, 255, 255)
RED_PRICE = (200, 40, 40, 255)


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])
    g = Game()
    g._start_new_game()
    g.test_mouse = mouse
    g.played = []
    monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
    g.game_state.increase_money(10_000 - g.game_state.money)
    g._snap_money()
    return g


def add_tower(game, tower_type=2, level=1, row=8, col=8):
    tower = TowerFactory.create(
        tower_type,
        row,
        col,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
        level=level,
    )
    game.towers.insert(0, tower)
    return tower


def set_money(game, money):
    gs = game.game_state
    if gs.money > money:
        gs.decrease_money(gs.money - money)
    else:
        gs.increase_money(money - gs.money)


def settle(game):
    game._update_game(SLIDE_MS + 50)


def event(game, kind, pos, button=1):
    game.test_mouse["pos"] = pos
    game._update_game(0)  # the mouse and the cursor's tile follow
    game.handle_event(pygame.event.Event(kind, button=button, pos=pos))


def click(game, pos, button=1):
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        event(game, kind, pos, button)


def press_key(game, key):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))


def screen_pos(game, tower):
    p = game.camera.world_to_screen(tower.position)
    return (int(p.x), int(p.y))


def select(game, tower):
    game.game_state.selected_tower = tower
    settle(game)


def obj(game, name):
    return game.panel_manager["game"][name]


def at(game, name):
    return obj(game, name).rect.center


def price(game, which):
    return obj(game, f"tower_info_{which}_price")


def cursor_at(game, pos):
    game.test_mouse["pos"] = pos
    game._update_game(0)
    states = []
    game.mouse.set_cursor_state = states.append
    game._update_cursor()
    return states[-1]


def sound(game, key):
    return str(game.assets.sound_path(key))


@pytest.fixture
def tower(game):
    tower = add_tower(game)
    game.camera.center_on(tower.position)
    click(game, screen_pos(game, tower))
    settle(game)
    return tower


def test_clicking_a_tower_shows_both_buttons_with_their_prices(game, tower):
    assert game.tower_info.tower is tower
    for name in (UPGRADE_BUTTON, SELL_BUTTON):
        assert obj(game, name).active and obj(game, name).visible
    assert price(game, "upgrade").text == "340 $"
    assert price(game, "upgrade").color == GREEN_PRICE
    assert price(game, "sell").text == f"{tower.sell_price} $"
    assert obj(game, UPGRADE_BUTTON).state is None
    assert obj(game, "tower_info_upgrade_icon").state is None
    assert not obj(game, "tower_info_upgrade_max").active


def test_the_buttons_are_children_of_the_info_panel(game, tower):
    bg = obj(game, "tower_info_bg")
    for name in ACTION_OBJECTS:
        parent = obj(game, name)
        while parent.rect.parent.game_object is not bg:
            parent = parent.rect.parent.game_object


def test_upgrade_pays_once_keeps_the_panel_open_and_updates_it(game, tower):
    click(game, at(game, UPGRADE_BUTTON))

    assert (tower.level, game.game_state.money) == (2, 10_000 - 340)
    assert game.game_state.selected_tower is tower
    assert game.tower_info.tower is tower
    assert price(game, "upgrade").text == "600 $"
    assert price(game, "sell").text == f"{tower.sell_price} $"
    assert game.played == [str(game.click_sound_path)]


def test_an_unaffordable_upgrade_is_grayed_and_refused(game, tower):
    set_money(game, 339)
    settle(game)
    assert obj(game, UPGRADE_BUTTON).state == "short"
    assert obj(game, "tower_info_upgrade_icon").state == "short"
    assert price(game, "upgrade").color == RED_PRICE
    game.played.clear()

    click(game, at(game, UPGRADE_BUTTON))

    assert (tower.level, game.game_state.money) == (1, 339)
    assert game.game_state.selected_tower is tower
    assert game.played == [sound(game, "denied")]
    assert game.hud.is_flashing


def test_the_top_level_shows_max_and_takes_no_click(game):
    tower = add_tower(game, level=3)
    game.camera.center_on(tower.position)
    select(game, tower)
    button = obj(game, UPGRADE_BUTTON)
    assert button.state == "maxed"
    assert obj(game, "tower_info_upgrade_max").active
    assert not obj(game, "tower_info_upgrade_icon").active
    assert not price(game, "upgrade").active

    click(game, button.rect.center)

    assert (tower.level, game.game_state.money) == (3, 10_000)
    assert game.game_state.selected_tower is tower
    assert game.played == []
    assert cursor_at(game, button.rect.center) == POINTER
    assert cursor_at(game, at(game, SELL_BUTTON)) == HAND


@pytest.mark.parametrize("level", [1, 3])
def test_a_wreck_has_the_wrench_and_is_repaired_at_any_level(game, level):
    tower = add_tower(game, level=level)
    game.camera.center_on(tower.position)
    tower.hp = 0
    select(game, tower)
    cost = tower.repair_price
    assert obj(game, "tower_info_upgrade_icon").state == "wreck"
    assert price(game, "upgrade").text == f"{cost} $"
    assert price(game, "sell").text == f"{tower.sell_price} $"

    click(game, at(game, UPGRADE_BUTTON))

    assert (tower.hp, tower.level) == (tower.max_hp, level)
    assert game.game_state.money == 10_000 - cost
    assert game.tower_info.tower is tower


def test_an_unaffordable_repair_is_grayed_and_refused(game):
    tower = add_tower(game)
    game.camera.center_on(tower.position)
    tower.hp = 0
    set_money(game, tower.repair_price - 1)
    select(game, tower)
    assert obj(game, UPGRADE_BUTTON).state == "short"
    assert obj(game, "tower_info_upgrade_icon").state == "wreck_short"
    game.played.clear()

    click(game, at(game, UPGRADE_BUTTON))

    assert tower.is_destroyed()
    assert game.played == [sound(game, "denied")]


def test_sell_refunds_closes_the_panel_and_keeps_the_bookkeeping(game, tower):
    other = add_tower(game, row=4, col=4)
    sold = []
    game.tower_controller._on_tower_sold = lambda t, index: sold.append((t, index))
    refund = tower.sell_price
    index = game.towers.index(tower)

    click(game, at(game, SELL_BUTTON))

    assert game.towers == [other]
    assert game.game_state.money == 10_000 + refund
    assert game.game_state.selected_tower is None
    assert sold == [(tower, index)]
    assert game.place_sell_feedback.coins
    settle(game)
    assert not game.tower_info.is_open


@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
def test_a_press_for_one_tower_does_not_act_on_another(game, tower, button):
    other = add_tower(game, row=4, col=4)
    pos = at(game, button)

    event(game, pygame.MOUSEBUTTONDOWN, pos)
    select(game, other)
    event(game, pygame.MOUSEBUTTONUP, pos)

    assert (tower.level, other.level) == (1, 1)
    assert set(game.towers) == {tower, other}
    assert game.game_state.money == 10_000


def test_a_release_without_a_press_on_the_button_does_nothing(game, tower):
    pos = at(game, SELL_BUTTON)

    # On the panel's edge: a press on the map would start a box there.
    left, top = obj(game, "tower_info_bg").rect.topleft
    event(game, pygame.MOUSEBUTTONDOWN, (left + 2, top + 2))
    event(game, pygame.MOUSEBUTTONUP, pos)

    assert tower in game.towers
    assert game.game_state.selected_tower is tower


@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
def test_a_click_does_not_also_pick_what_is_under_the_panel(game, tower, button):
    pos = at(game, button)
    under = add_tower(game, row=4, col=4)
    # Scroll so that `under` sits right below the button.
    offset = Vector2(game.camera.world_to_screen(under.position)) - Vector2(pos)
    view_center = Vector2(game.camera.screen_to_world(game.game_area.center))
    game.camera.center_on(view_center + offset / game.camera.scale)

    click(game, pos)

    assert game.game_state.selected_tower is not under
    assert under.level == 1 and under in game.towers


def test_a_tower_where_the_old_buttons_were_is_selected(game, tower):
    x, y = screen_pos(game, tower)
    above = (x - 30, y - 80)  # where the upgrade button hung
    world = game.camera.screen_to_world(above)
    other = add_tower(game, row=int(world[1] // 64), col=int(world[0] // 64))

    click(game, above)

    assert game.game_state.selected_tower is other
    assert tower.level == 1 and game.game_state.money == 10_000


@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
def test_tab_hides_the_buttons_and_they_take_no_click(game, tower, button):
    pos = at(game, button)
    press_key(game, pygame.K_TAB)
    settle(game)
    assert not any(obj(game, name).visible for name in ACTION_OBJECTS)
    assert not game.tower_controller.is_over_ui(pos)
    assert cursor_at(game, pos) != HAND

    click(game, pos)

    assert (tower.level, game.game_state.money) == (1, 10_000)
    assert tower in game.towers


@pytest.mark.parametrize("hide_bar", [False, True])
@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
def test_while_placing_a_click_neither_sells_nor_upgrades(
    game, tower, button, hide_bar
):
    game.set_toggle("hide_tower_panel_while_placing", hide_bar)
    pos = at(game, button)
    press_key(game, pygame.K_1)
    game.game_state.selected_tower = tower  # (a pick clears it)
    settle(game)
    assert not obj(game, button).visible

    click(game, pos)

    assert tower.level == 1 and tower in game.towers


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_behind_a_popup_the_buttons_do_nothing(game, tower, popup):
    positions = [at(game, UPGRADE_BUTTON), at(game, SELL_BUTTON)]
    getattr(game, popup).open()

    for pos in positions:
        click(game, pos)

    assert tower.level == 1 and tower in game.towers
    assert game.game_state.money == 10_000


def test_the_hand_shows_over_the_buttons(game, tower):
    for name in (UPGRADE_BUTTON, SELL_BUTTON):
        assert cursor_at(game, at(game, name)) == HAND
    set_money(game, 0)
    settle(game)
    assert cursor_at(game, at(game, UPGRADE_BUTTON)) == HAND  # like a grayed buy


def move(game, pos):
    game.test_mouse["pos"] = pos
    game._update_game(0)
    game.handle_event(
        pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))
    )


def frame(game):
    game.update()


MAP_SPOT = (900, 100)


def open_and_close_the_pause_menu_after_the_release(game, pos):
    game.on_exit_request()  # Esc, the button still held
    frame(game)
    event(game, pygame.MOUSEBUTTONUP, pos)
    click(game, at(game, "pause_back"))
    event(game, pygame.MOUSEBUTTONDOWN, MAP_SPOT)


def open_and_close_the_pause_menu_while_held(game, pos):
    game.on_exit_request()
    frame(game)
    game.on_exit_request()
    frame(game)


def close_the_pause_menu_on_a_second_press(game, pos):
    game.on_exit_request()
    frame(game)
    event(game, pygame.MOUSEBUTTONDOWN, MAP_SPOT)  # the first release got lost
    game.on_exit_request()
    frame(game)


def tab_twice(game, pos):
    press_key(game, pygame.K_TAB)
    press_key(game, pygame.K_TAB)
    settle(game)


def lose_focus(game, pos):
    game.toggles["pause_on_focus_loss"] = False
    game.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))


def rebuild_the_panels(game, pos):
    resize(game, game.window.get_size())


def open_a_popup_from_the_battle(game, pos):
    game.victory_panel.open()
    frame(game)
    game.victory_panel.close()


@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
@pytest.mark.parametrize(
    "interrupt",
    [
        open_and_close_the_pause_menu_after_the_release,
        open_and_close_the_pause_menu_while_held,
        close_the_pause_menu_on_a_second_press,
        tab_twice,
        lose_focus,
        rebuild_the_panels,
        open_a_popup_from_the_battle,
    ],
)
def test_a_press_that_was_cut_off_never_acts(game, tower, button, interrupt):
    pos = at(game, button)
    event(game, pygame.MOUSEBUTTONDOWN, pos)

    interrupt(game, pos)
    event(game, pygame.MOUSEBUTTONUP, at(game, button))

    assert tower in game.towers and tower.level == 1
    assert game.game_state.money == 10_000


@pytest.mark.parametrize("button", [UPGRADE_BUTTON, SELL_BUTTON])
def test_a_press_on_the_other_button_does_not_act_on_release(game, tower, button):
    other = SELL_BUTTON if button == UPGRADE_BUTTON else UPGRADE_BUTTON

    event(game, pygame.MOUSEBUTTONDOWN, at(game, other))
    event(game, pygame.MOUSEBUTTONUP, at(game, button))

    assert tower in game.towers and tower.level == 1


def sell_it(game):
    click(game, at(game, SELL_BUTTON))


def deselect_by_right_click(game):
    click(game, at(game, SELL_BUTTON), button=3)


def select_a_plane(game):
    game.game_state.selected_tower = add_tower(game, tower_type=4)


def hide_with_tab(game):
    press_key(game, pygame.K_TAB)
    settle(game)
    press_key(game, pygame.K_TAB)


def place_and_cancel(game):
    press_key(game, pygame.K_1)
    settle(game)
    press_key(game, pygame.K_1)


@pytest.mark.parametrize(
    "hide",
    [sell_it, deselect_by_right_click, select_a_plane, hide_with_tab, place_and_cancel],
)
def test_a_button_hidden_under_the_mouse_comes_back_unlit(game, tower, hide):
    other = add_tower(game, row=4, col=4)
    button = obj(game, SELL_BUTTON)
    move(game, button.rect.center)
    assert button.hovered

    hide(game)
    settle(game)
    select(game, other)

    assert button.active and button.visible
    assert not button.hovered


def test_moving_onto_a_shown_button_lights_it(game, tower):
    move(game, at(game, SELL_BUTTON))
    settle(game)

    assert obj(game, SELL_BUTTON).hovered


def fill_color(game, name):
    """The color at the middle of the button's top edge area, as it is drawn now
    (left of its price, above its icon's reach)."""
    button = obj(game, name)
    return button._active_surface.get_at((button.rect.width // 2, 6))


def looks_lit(game, name):
    button = obj(game, name)
    return pygame.image.tobytes(button._active_surface, "RGBA") == pygame.image.tobytes(
        button.images["lit"], "RGBA"
    )


def looks_plain(game, name, state=None):
    button = obj(game, name)
    return pygame.image.tobytes(button._active_surface, "RGBA") == pygame.image.tobytes(
        button.images[state], "RGBA"
    )


@pytest.mark.parametrize("name", [UPGRADE_BUTTON, SELL_BUTTON])
def test_a_hovered_button_keeps_its_color_and_gets_lighter(game, tower, name):
    idle = fill_color(game, name)

    move(game, at(game, name))
    settle(game)
    lit = fill_color(game, name)

    assert looks_lit(game, name)
    for before, after in zip(idle[:3], lit[:3]):
        assert after == min(255, before + HOVER_LIFT)
    move(game, MAP_SPOT)
    settle(game)
    assert fill_color(game, name) == idle


def test_an_unaffordable_button_has_no_hover_look(game, tower):
    set_money(game, 0)
    settle(game)
    move(game, at(game, UPGRADE_BUTTON))
    settle(game)

    assert looks_plain(game, UPGRADE_BUTTON, "short")
    assert cursor_at(game, at(game, UPGRADE_BUTTON)) == HAND


def test_the_hover_look_follows_the_money_under_a_resting_mouse(game, tower):
    move(game, at(game, UPGRADE_BUTTON))
    settle(game)
    assert looks_lit(game, UPGRADE_BUTTON)

    set_money(game, 0)
    settle(game)
    assert looks_plain(game, UPGRADE_BUTTON, "short")

    set_money(game, 10_000)
    settle(game)
    assert looks_lit(game, UPGRADE_BUTTON)


def test_an_upgrade_to_the_top_level_ends_the_hover_look(game, tower):
    move(game, at(game, UPGRADE_BUTTON))
    for _ in range(2):
        click(game, at(game, UPGRADE_BUTTON))
    settle(game)

    assert tower.level == 3
    assert looks_plain(game, UPGRADE_BUTTON, "maxed")


def test_a_maxed_tower_wrecked_under_the_mouse_lights_the_repair_button(game):
    tower = add_tower(game, level=3)
    game.camera.center_on(tower.position)
    select(game, tower)
    move(game, at(game, UPGRADE_BUTTON))
    settle(game)
    assert looks_plain(game, UPGRADE_BUTTON, "maxed")

    tower.hp = 0
    settle(game)

    assert looks_lit(game, UPGRADE_BUTTON)


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


@pytest.mark.parametrize("size", [(640, 360), (1280, 1024), *COMMON_RESOLUTIONS])
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_panel_and_buttons_fit_at_every_size_and_step(
    game, monkeypatch, language, size
):
    monkeypatch.setattr(BaseTower, "sell_price", property(lambda self: 99_999))
    monkeypatch.setattr(BaseTower, "upgrade_price", property(lambda self: 99_999))
    tower = add_tower(game)
    resize(game, size)
    game.set_language(language)
    window = pygame.Rect((0, 0), size)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        select(game, tower)
        bg = obj(game, "tower_info_bg").rect
        bottom = obj(game, "tower_info_actions_bg").rect
        assert (bottom.left, bottom.top, bottom.width) == (bg.left, bg.bottom, bg.width)
        whole = bg.union(bottom)
        assert window.contains(whole), step
        for other in ("coin_text", "tower_panel_bg", "control_panel_bg"):
            assert not whole.colliderect(obj(game, other).rect), (step, other)
        upgrade = obj(game, UPGRADE_BUTTON).rect
        sell = obj(game, SELL_BUTTON).rect
        assert not upgrade.colliderect(sell), step
        for button, which in ((upgrade, "upgrade"), (sell, "sell")):
            assert bottom.contains(button), step
            icon = obj(game, f"tower_info_{which}_icon").rect
            text = price(game, which).rect
            assert button.contains(icon) and button.contains(text), (step, which)
            assert icon.right <= text.left, (step, which)
