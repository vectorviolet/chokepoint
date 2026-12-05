"""Hiding HUD panels while a tower is being placed (#138), on a real Game() (saves
in a temporary directory): what hides, that nothing hidden takes a click, and that
everything comes back after a purchase or a right-click cancel, with the GAME tab's
"Hide tower panel while placing" setting on and off. Also the spend effect (#139)."""

import pygame
import pytest

from app.game import Game
from gameplay.towers import TowerFactory
from ui.game_hud import SPEND_TINT_MS
from ui.hud_slide import PLACEMENT_HIDDEN, SLIDE_MS
from ui.spend_feedback import TEXT_LIFE_MS

HIDE_BAR = "hide_tower_panel_while_placing"


@pytest.fixture
def game(monkeypatch, fake_ticks):
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    g = Game()
    g._start_new_game()
    g.game_state.money = 10_000
    return g


def settle(game):
    game._update_game(SLIDE_MS + 50)


def click(game, pos, button=1):
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=button, pos=pos))


def press(game, key):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def start_placing(game, tower_type=1):
    press(game, getattr(pygame, f"K_{tower_type}"))
    assert game.tower_controller.buying_tower_type == tower_type
    settle(game)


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


def hud_rest(game):
    """Each group's resting visibility by name."""
    return {
        name: all(obj.visible for obj in group.objects)
        for name, group in game.hud_slide.groups.items()
    }


# ── what hides ────────────────────────────────────────────────────────────────


def test_placing_hides_every_panel_but_the_money_and_the_tower_bar(game):
    start_placing(game)

    shown = hud_rest(game)
    assert shown["money"] and shown["tower_bar"]
    for name in PLACEMENT_HIDDEN:
        assert not shown[name], name
        assert game.hud_slide.groups[name].hidden == 1.0  # fully slid away


def test_the_setting_also_hides_the_tower_bar(game):
    game.set_toggle(HIDE_BAR, True)
    start_placing(game)

    shown = hud_rest(game)
    assert not shown["tower_bar"]
    assert shown["money"]


def test_the_setting_is_off_by_default(game):
    assert game.toggles[HIDE_BAR] is False


def test_keys_1_to_4_still_switch_the_type_with_the_bar_hidden(game):
    game.set_toggle(HIDE_BAR, True)
    start_placing(game, 1)

    press(game, pygame.K_2)

    assert game.tower_controller.buying_tower_type == 2
    assert not hud_rest(game)["tower_bar"]


# ── nothing hidden can be clicked ─────────────────────────────────────────────


@pytest.mark.parametrize("hide_bar", [False, True])
def test_hidden_objects_are_not_over_the_ui_so_a_click_there_reaches_the_map(
    game, hide_bar
):
    game.set_toggle(HIDE_BAR, hide_bar)
    start_placing(game)
    controller = game.tower_controller
    hidden = [*PLACEMENT_HIDDEN, *(["tower_bar"] if hide_bar else [])]
    panel = game.panel_manager["game"]

    for name in hidden:
        for obj in game.hud_slide.groups[name].objects:
            assert not obj.visible
    # The control panel's own buttons are no longer "UI" under the cursor.
    for name in ("start_pause_button", "menu_button", "speed_toggle_button"):
        assert not controller._is_over_ui(panel[name].rect.center)
    assert controller._is_over_ui(panel["coin_text"].rect.center)  # money stays


def test_a_hidden_control_button_takes_no_click_while_placing(game):
    start_placing(game)
    button = game.panel_manager["game"]["start_pause_button"]
    started = game.game_state.is_started

    click(game, button.rect.center)

    assert game.game_state.is_started == started
    # The click reached the map: it placed the type-1 tower being bought there.
    assert [t.tower_type for t in game.towers] == [1]


def test_hidden_tower_bar_buttons_take_no_click(game):
    game.set_toggle(HIDE_BAR, True)
    start_placing(game, 1)
    button = game.panel_manager["game"]["buy_tower_2"]

    click(game, button.rect.center)

    # Not switched to type 2: the click reached the map and placed the type-1 tower.
    assert [t.tower_type for t in game.towers] == [1]
    assert game.buy_tooltip.tower_type is None
    game._update_game(16)
    assert game.buy_tooltip.tower_type is None  # and no tooltip on hover


def test_visible_tower_bar_still_switches_by_click_when_the_setting_is_off(game):
    start_placing(game, 1)
    button = game.panel_manager["game"]["buy_tower_2"]

    click(game, button.rect.center)

    assert game.tower_controller.buying_tower_type == 2


def test_the_selected_towers_buttons_are_neither_drawn_nor_clickable(game):
    game.set_toggle("keep_selection_while_buying", True)
    tower = TowerFactory.create(
        1, 5, 5, game.tower_config, game.assets, game.audio, game.tilemap.map_width
    )
    game.towers.append(tower)
    game.game_state.selected_tower = tower
    money = game.game_state.money
    start_placing(game)
    drawn = []
    tower.draw_selected_ui = lambda *args: drawn.append(args)

    game._draw_selected_tower_ui()
    sell = tower.position + pygame.Vector2(30, -60)
    click(game, tuple(int(v) for v in game.camera.world_to_screen(sell)))

    assert drawn == []
    assert tower in game.towers  # not sold
    assert game.game_state.money <= money  # nothing refunded


# ── everything comes back ─────────────────────────────────────────────────────


@pytest.mark.parametrize("hide_bar", [False, True])
@pytest.mark.parametrize("how", ["purchase", "cancel"])
def test_everything_is_restored_when_placement_ends(game, hide_bar, how):
    game.set_toggle(HIDE_BAR, hide_bar)
    start_placing(game)

    if how == "purchase":
        click(game, free_tile_pos(game))
        assert len(game.towers) == 1
    else:
        click(game, (900, 500), button=3)
    assert game.tower_controller.buying_tower_type == 0
    settle(game)

    assert all(hud_rest(game).values())
    assert all(group.hidden == 0.0 for group in game.hud_slide.groups.values())
    # and the restored buttons take clicks again
    button = game.panel_manager["game"]["buy_tower_2"]
    click(game, button.rect.center)
    assert game.tower_controller.buying_tower_type == 2


def test_keep_placing_keeps_the_panels_hidden_until_it_ends(game):
    game.keep_placing = True
    start_placing(game)

    click(game, free_tile_pos(game))
    settle(game)

    assert game.tower_controller.buying_tower_type == 1
    assert not hud_rest(game)["controls"]


@pytest.mark.parametrize("how", ["purchase", "cancel"])
def test_selection_after_placement_with_keep_selection_off_and_on(game, how):
    tower = TowerFactory.create(
        1, 5, 5, game.tower_config, game.assets, game.audio, game.tilemap.map_width
    )
    game.towers.append(tower)
    game.tower_controller.tower_positions.add((5, 5))
    game.game_state.selected_tower = tower
    game.set_toggle("keep_selection_while_buying", True)
    start_placing(game)

    # Keep selection while buying: the tower stays selected (range ring) while placing,
    # with its info panel slid away.
    assert game.game_state.selected_tower is tower
    assert game._selected_tower() is tower
    assert not hud_rest(game)["tower_info"]

    if how == "purchase":
        click(game, free_tile_pos(game))
        assert game.game_state.selected_tower is tower  # a purchase keeps it
        settle(game)
        assert hud_rest(game)["tower_info"] and game.tower_info.is_open
    else:
        click(game, (900, 500), button=3)
        assert game.game_state.selected_tower is None  # a cancel clears it
        settle(game)
        assert not game.tower_info.is_open


def test_keep_selection_off_deselects_when_the_pick_starts(game):
    tower = TowerFactory.create(
        1, 5, 5, game.tower_config, game.assets, game.audio, game.tilemap.map_width
    )
    game.towers.append(tower)
    game.game_state.selected_tower = tower

    start_placing(game)

    assert game.game_state.selected_tower is None
    assert not game.tower_info.is_open


def test_tab_and_placement_hide_independently(game):
    game.hud_slide.toggle()  # Tab: everything hidden
    settle(game)
    start_placing(game)
    game.tower_controller.cancel()
    settle(game)

    assert not any(hud_rest(game).values())  # still Tab-hidden after the placement

    game.hud_slide.toggle()
    settle(game)
    assert all(hud_rest(game).values())


def test_a_counter_peeking_under_tab_stays_through_a_placement(game):
    game.hud_slide.toggle()
    settle(game)
    game.game_state.increase_money(5)  # the money counter peeks back
    assert hud_rest(game)["money"]
    start_placing(game)

    assert hud_rest(game)["money"]  # the placement didn't send it away again
    assert not hud_rest(game)["lives"]


def test_lives_do_not_peek_back_during_a_placement(game):
    start_placing(game)

    game.game_state.decrease_lives(1)
    settle(game)

    assert not hud_rest(game)["lives"]


# ── the setting is saved and reset like the others ────────────────────────────


def test_the_setting_is_saved_and_reset(game):
    game.set_toggle(HIDE_BAR, True)
    game._save_settings()
    assert game.settings_store.load()[HIDE_BAR] is True

    game._reset_settings()

    assert game.toggles[HIDE_BAR] is False
    assert game.settings_store.load()[HIDE_BAR] is False


# ── #139: the spend effect ────────────────────────────────────────────────────


def spend_events(game):
    return len(game.spend_feedback.texts)


def test_buying_a_tower_shows_the_effect_once(game):
    start_placing(game)

    click(game, free_tile_pos(game))

    assert spend_events(game) == 1
    assert game.hud.is_tinted
    assert game.hud.coin_text.color == (255, 0, 0, 255)


def test_upgrading_a_tower_shows_the_effect_once(game):
    tower = TowerFactory.create(
        2, 5, 5, game.tower_config, game.assets, game.audio, game.tilemap.map_width
    )
    game.towers.append(tower)
    game.game_state.selected_tower = tower
    upgrade_pos = tower._upgrade_hit_rect(game.camera).center

    click(game, upgrade_pos)

    assert tower.level == 2
    assert spend_events(game) == 1


def test_the_plane_upgrade_shows_the_effect_once(game):
    press(game, pygame.K_u)

    assert game.game_state.planes_upgraded
    assert spend_events(game) == 1
    press(game, pygame.K_u)  # bought: nothing more spent
    assert spend_events(game) == 1


def test_a_refused_purchase_spends_nothing_so_no_spend_effect(game):
    game.game_state.money = 0
    press(game, pygame.K_u)

    assert spend_events(game) == 0
    assert not game.hud.is_tinted


def test_earning_coins_shows_no_spend_effect(game):
    game.game_state.increase_money(100)

    assert spend_events(game) == 0


def test_the_effect_uses_real_time_ends_and_the_tint_fades(game):
    game.game_state.decrease_money(50)
    assert game.hud.is_tinted

    game._update_game(SPEND_TINT_MS + 10)
    assert not game.hud.is_tinted
    assert game.hud.coin_text.color == (255, 255, 255, 255)
    assert spend_events(game) == 1  # the text is still rising
    game._update_game(TEXT_LIFE_MS)
    assert spend_events(game) == 0


def test_reduce_flashing_skips_the_tint_but_keeps_the_text(game):
    game.set_toggle("reduce_flashing", True)

    game.game_state.decrease_money(50)

    assert not game.hud.is_tinted
    assert spend_events(game) == 1


def test_a_new_game_clears_the_effect(game):
    game.game_state.decrease_money(50)

    game._start_new_game()

    assert spend_events(game) == 0
