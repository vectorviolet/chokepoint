"""Wrecks (#164): a ground tower whose HP runs out stays on its tile as a base
without a turret, which the player repairs or sells; Repair all and its key."""

from functools import partial

import pygame
import pytest
from pygame.math import Vector2

import app.game
from app.game import Game
from app.key_bindings import KeyBindings
from gameplay.combat.projectile import Projectile
from gameplay.combat.tank import Tank, TankBullet
from gameplay.combat.targeting import TowerGrid
from gameplay.towers import PLANE_TYPE, TowerFactory
from gameplay.towers.wrecks import repair_all, wrecks
from pygamine import SaveStore
from ui.debug_borders import drawn_boxes
from ui.tower_info import SELL_BUTTON, UPGRADE_BUTTON
from ui.tower_info import stat_texts

TANK = 5

# (type, level): spent, repair, sale as a wreck, sale standing (the issue's table)
PRICES = {
    (1, 1): (100, 50, 30, 70),
    (2, 1): (160, 80, 48, 112),
    (2, 2): (500, 250, 150, 350),
    (2, 3): (1100, 550, 330, 770),
    (3, 1): (280, 140, 84, 196),
    (3, 2): (840, 420, 252, 588),
}


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    g = Game()
    g._start_new_game()
    g.played = []
    monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
    g.towers.clear()
    g.enemies.clear()
    return g


def add_tower(game, tower_type=2, level=1, row=10, col=10):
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
    tower.now = game.game_state.time_ms
    game.towers.append(tower)
    return tower


def wreck(game, tower):
    tower.decrease_hp(tower.hp, game)
    assert tower.is_destroyed()
    return tower


def set_money(game, money):
    gs = game.game_state
    if gs.money > money:
        gs.decrease_money(gs.money - money)
    else:
        gs.increase_money(money - gs.money)


def make_tank(game, pos):
    return Tank(1, TANK, 1, [Vector2(pos)], game.assets)


def click_button(game, tower, name):
    """A real click on the info panel button `name` with `tower` selected."""
    game.game_state.selected_tower = tower
    game.tower_info.show(tower)
    pos = panel(game)[name].rect.center
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))


def press(game, key, **extra):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, **extra))


def panel(game):
    return game.panel_manager["game"]


# ── prices ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", PRICES)
def test_the_prices_match_the_issues_table_exactly(game, kind):
    tower_type, level = kind
    spent, repair, wreck_sale, sale = PRICES[kind]
    tower = add_tower(game, tower_type, level)

    assert (tower.spent, tower.sell_price) == (spent, sale)
    wreck(game, tower)
    assert (tower.repair_price, tower.sell_price) == (repair, wreck_sale)


# ── becoming a wreck ─────────────────────────────────────────────────────────


def test_a_wreck_keeps_its_place_level_and_record(game):
    tower = add_tower(game, level=2)
    tower.record_kill(40)

    wreck(game, tower)
    game._tick()

    assert game.towers == [tower]
    assert (tower.level, tower.kills, tower.money_earned) == (2, 1, 40)
    assert (tower.row, tower.col) in game.tower_controller.tower_positions
    game.tower_controller.buying_tower_type = 1
    assert not game.tower_controller.is_placeable(tower.row, tower.col)


def test_a_wreck_neither_aims_nor_fires(game):
    tower = wreck(game, add_tower(game, tower_type=1))
    game.game_state.is_started = True
    game.wave_manager = None
    enemy = make_tank(game, tower.position + Vector2(100, 0))
    enemy.range = 0  # it shoots nothing back
    game.enemies.append(enemy)

    for _ in range(400):
        game._tick()

    assert tower.aim_angle is None and tower.bullets == []
    assert enemy.hp == enemy.max_hp


def test_a_wrecks_shot_in_flight_lands_and_is_credited_to_it(game):
    tower = add_tower(game)
    game.game_state.is_started = True
    game.wave_manager = None
    # On the map's path (a one-point path would have it escape at once).
    enemy = Tank(1, TANK, 1, game.tilemap.waypoints, game.assets)
    enemy.position = tower.position + Vector2(150, 0)
    enemy.rect.center = enemy.position
    enemy.move = lambda game_speed: None
    enemy.range = 0
    enemy.hp = 1
    game.enemies.append(enemy)
    tower.bullets.append(Projectile(enemy, tower))

    wreck(game, tower)
    for _ in range(200):
        game._tick()

    assert enemy not in game.enemies
    assert tower.kills == 1 and tower.bullets == []


def test_a_wreck_draws_no_turret_range_or_hp_bar(game):
    tower = add_tower(game)
    wreck(game, tower)

    assert len(tower.flash_parts()) == 1  # the platform alone
    assert len(drawn_boxes(game.camera, tower)) == 1
    game.game_state.selected_tower = tower
    drawn = []
    tower.draw_range = lambda *a: drawn.append(a)
    game._draw_ground_towers(game.window, game.camera)
    assert drawn == []


def test_a_selected_wreck_gets_no_hp_bar(game, monkeypatch):
    tower = wreck(game, add_tower(game))
    game.game_state.selected_tower = tower
    bars = []
    monkeypatch.setattr("ui.hp_bar.draw", lambda *a, **k: bars.append(a))

    game._draw_hp_bars(game.window, game.camera)

    assert bars == []


def test_the_panel_shows_a_wreck_with_no_hp_and_no_previews(game):
    tower = wreck(game, add_tower(game))

    texts = stat_texts(tower)

    assert texts["hp"] == f"0 / {tower.max_hp}"
    assert not any("→" in text for text in texts.values())


# ── tanks ────────────────────────────────────────────────────────────────────


def test_tanks_ignore_a_wreck_in_the_tick_it_falls(game):
    near = add_tower(game, row=10, col=10)
    far = add_tower(game, row=10, col=14)
    grid = TowerGrid(game.towers)
    assert grid.nearest(near.position)[0] is near

    wreck(game, near)
    assert grid.nearest(near.position)[0] is far  # the same, already built grid

    near.repair()
    assert grid.nearest(near.position)[0] is near


@pytest.mark.parametrize("repaired", [False, True])
def test_a_shell_already_flying_at_a_wreck_is_gone(game, repaired):
    tower = add_tower(game)
    tank = make_tank(game, tower.position + Vector2(300, 0))
    shell = TankBullet(tank, tower, tower.position + Vector2(10, 0))
    tank.bullets.append(shell)
    wreck(game, tower)
    blasts = len(game.death_feedback.tower_blasts)
    if repaired:  # before the shell moves again
        tower.repair()
    hp = tower.hp

    shell.update(game)

    assert tank.bullets == []
    assert tower.hp == hp
    assert len(game.death_feedback.tower_blasts) == blasts


def test_a_wreck_takes_no_more_damage(game):
    tower = wreck(game, add_tower(game))
    hp = tower.hp

    tower.decrease_hp(50, game)

    assert tower.hp == hp
    assert len(game.death_feedback.tower_blasts) == 1


def test_a_repaired_tower_explodes_again_when_it_falls_again(game):
    tower = wreck(game, add_tower(game))
    tower.repair()
    wreck(game, tower)

    assert len(game.death_feedback.tower_blasts) == 2
    assert tower.times_wrecked == 2


# ── repair and sale ──────────────────────────────────────────────────────────


def test_the_wrench_button_repairs_at_the_tower_level(game):
    tower = wreck(game, add_tower(game, level=3))
    set_money(game, tower.repair_price + 5)

    click_button(game, tower, UPGRADE_BUTTON)

    assert (tower.hp, tower.level) == (tower.max_hp, 3)
    assert game.game_state.money == 5
    assert game.game_state.selected_tower is tower


def test_a_repair_without_the_money_changes_nothing_and_keeps_it_selected(game):
    tower = wreck(game, add_tower(game))
    set_money(game, tower.repair_price - 1)

    click_button(game, tower, UPGRADE_BUTTON)

    assert tower.is_destroyed()
    assert game.game_state.money == tower.repair_price - 1
    assert game.game_state.selected_tower is tower


def test_a_working_tower_cannot_be_repaired_and_a_wreck_not_upgraded(game):
    tower = add_tower(game)
    set_money(game, 10_000)
    assert not tower.try_repair(game.game_state)

    wreck(game, tower)

    assert not tower.try_upgrade(game.game_state)
    assert game.game_state.money == 10_000


def test_selling_a_wreck_pays_the_wreck_price_and_frees_the_tile(game):
    tower = wreck(game, add_tower(game, level=2))
    set_money(game, 0)

    click_button(game, tower, SELL_BUTTON)
    game._tick()

    assert game.towers == [] and game.game_state.money == 150
    assert game.tower_controller.tower_positions == set()


def test_a_wreck_at_the_max_level_still_has_the_repair_button(game):
    tower = wreck(game, add_tower(game, level=3))
    set_money(game, tower.repair_price)

    click_button(game, tower, UPGRADE_BUTTON)

    assert not tower.is_destroyed()


def test_a_repaired_tower_is_like_a_newly_built_one(game):
    tower = add_tower(game, tower_type=1)
    tower.aim_angle = tower.barrel_angle = 90.0
    tower.last_reload_time = 123_456
    wreck(game, tower)
    game.game_state.time_ms = 50_000
    game._tick()

    tower.repair()

    assert tower.aim_angle is None
    assert tower.barrel_angle == tower.sprite_orientation
    assert tower.last_reload_time == 0
    assert tower.now == game.game_state.time_ms  # kept current while wrecked


# ── repair all ───────────────────────────────────────────────────────────────


def three_wrecks(game):
    """Repair prices 250, 50, 80, in list order."""
    towers = [
        add_tower(game, 2, 2, row=10, col=10),
        add_tower(game, 1, 1, row=10, col=12),
        add_tower(game, 2, 1, row=10, col=14),
    ]
    return [wreck(game, t) for t in towers]


@pytest.mark.parametrize(
    "money, repaired, left",
    [
        (1000, [True, True, True], 620),
        (379, [False, True, True], 249),  # the two cheapest
        (130, [False, True, True], 0),
        (129, [False, True, False], 79),
        (49, [False, False, False], 49),
    ],
)
def test_repair_all_takes_the_cheapest_first(game, money, repaired, left):
    towers = three_wrecks(game)
    set_money(game, money)

    assert repair_all(game.towers, game.game_state) == sum(repaired)

    assert [not t.is_destroyed() for t in towers] == repaired
    assert game.game_state.money == left


def test_repair_all_breaks_a_price_tie_by_list_order(game):
    first = wreck(game, add_tower(game, 1, row=10, col=10))
    second = wreck(game, add_tower(game, 1, row=10, col=12))
    set_money(game, 50)

    repair_all(game.towers, game.game_state)

    assert not first.is_destroyed() and second.is_destroyed()


def test_repair_all_spends_once(game):
    three_wrecks(game)
    set_money(game, 1000)
    spent = []
    game.game_state.add_spend_listener(spent.append)

    repair_all(game.towers, game.game_state)

    assert spent == [380]


@pytest.mark.parametrize("by_key", [True, False])
def test_the_key_and_the_button_repair_all(game, by_key):
    three_wrecks(game)
    set_money(game, 1000)
    button = panel(game)["repair_all_button"]
    if by_key:
        press(game, pygame.K_r)
    else:
        button.is_clicked = lambda *a: True
        game._handle_repair_all_button(
            pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=button.rect.center)
        )

    assert wrecks(game.towers) == []
    assert str(game.assets.sound_path("denied")) not in game.played


@pytest.mark.parametrize("any_wreck", [True, False])
def test_a_refused_repair_all_is_denied(game, any_wreck):
    """The money counter flashes only when money is the reason."""
    if any_wreck:
        three_wrecks(game)
    set_money(game, 10)

    press(game, pygame.K_r)

    assert game.played == [str(game.assets.sound_path("denied"))]
    assert game.hud.is_flashing == any_wreck
    assert game.game_state.money == 10


@pytest.mark.parametrize("money", [0, 1000])
def test_a_click_on_repair_all_with_no_wreck_flashes_nothing(game, money):
    set_money(game, money)
    button = panel(game)["repair_all_button"]
    button.is_clicked = lambda *a: True

    game._handle_repair_all_button(
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=button.rect.center)
    )

    assert game.played == [str(game.assets.sound_path("denied"))]
    assert not game.hud.is_flashing


def test_the_key_works_paused_but_not_behind_a_popup(game):
    towers = three_wrecks(game)
    set_money(game, 1000)
    game._open_pause_menu()
    press(game, pygame.K_r)
    assert all(t.is_destroyed() for t in towers)

    game._close_pause_menu()
    game.game_state.is_started = False
    press(game, pygame.K_r)
    assert wrecks(game.towers) == []


def test_the_button_follows_the_money_and_the_wrecks(game):
    button = panel(game)["repair_all_button"]
    icon = panel(game)["repair_all_button_icon"]
    price = panel(game)["repair_all_price_text"]

    def looks():
        game.hud.update(16)
        return button.state, icon.state, price.active and price.text

    set_money(game, 1000)
    assert looks() == ("disabled", "disabled", False)  # no wreck
    three_wrecks(game)
    assert looks() == ("ready", None, "380 $")
    set_money(game, 50)  # the cheapest only
    assert looks() == ("ready", None, "380 $")
    set_money(game, 49)
    assert looks() == ("disabled", "disabled", "380 $")
    set_money(game, 1000)
    press(game, pygame.K_r)
    assert looks() == ("disabled", "disabled", False)


def test_the_button_survives_a_panel_rebuild(game):
    three_wrecks(game)
    set_money(game, 1000)

    game.on_canvas_resized((1280, 720))
    game.hud.update(16)

    assert panel(game)["repair_all_button"].state == "ready"
    assert panel(game)["repair_all_price_text"].text == "380 $"


# ── saves ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("hp", [0, -15])
def test_a_wreck_loads_as_a_wreck_without_a_blast(game, hp):
    tower = add_tower(game, level=2)
    tower.hp = hp
    keys = list(tower.to_save())
    game._save_game()

    game._load_game()
    game._tick()

    (loaded,) = game.towers
    assert loaded.is_destroyed() and loaded.hp == hp
    assert (loaded.level, list(loaded.to_save())) == (2, keys)
    assert game.death_feedback.tower_blasts == []
    assert str(game.assets.sound_path("heavy_destroyed")) not in game.played


# ── the menu demo, planes ────────────────────────────────────────────────────


def test_a_plane_is_never_a_wreck(game):
    plane = add_tower(game, PLANE_TYPE, row=0, col=0)

    assert wrecks([plane]) == []


def test_the_menu_demo_starts_over_once_too_few_towers_stand(game):
    demo = game.menu_demo
    assert not demo._run_is_over()

    for tower in demo.towers:
        if not tower.is_flying:
            tower.hp = 0

    assert demo._run_is_over()
    assert demo._working_ground_towers() == []


# ── key bindings saved before Repair all existed ─────────────────────────────


def old_bindings(**changes):
    data = KeyBindings().to_dict()
    del data["repair_all"]
    return {**data, **changes}


def test_an_old_settings_file_gets_r(game):
    bindings = KeyBindings()

    assert bindings.load(old_bindings(upgrade_planes="i"))

    assert bindings.key_for("repair_all") == pygame.K_r
    assert bindings.key_for("upgrade_planes") == pygame.K_i


@pytest.mark.parametrize(
    "changes, spare",
    [
        ({"upgrade_planes": "r"}, pygame.K_t),
        ({"upgrade_planes": "r", "move_up": "t"}, pygame.K_y),
    ],
)
def test_an_old_file_that_uses_r_keeps_the_players_keys(game, changes, spare):
    bindings = KeyBindings()

    assert bindings.load(old_bindings(**changes))

    assert bindings.key_for("upgrade_planes") == pygame.K_r
    assert bindings.key_for("repair_all") == spare


def test_a_file_that_binds_r_twice_is_still_refused(game):
    bindings = KeyBindings()

    assert not bindings.load(
        {**KeyBindings().to_dict(), "repair_all": "r", "upgrade_planes": "r"}
    )
