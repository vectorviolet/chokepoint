"""The keys that act on the selected tower (#272): E upgrades it (a wreck:
repairs it), X sells it, the KEYS tab's two rows for them, old settings files and
the tooltips of the info panel's buttons, through real events on a real Game(),
on the desktop and in the fake browser."""

from functools import partial

import pygame
import pytest
from pygame.math import Vector2
from pygamine import SaveStore
from pygamine.ui_widgets.tooltip import DEFAULT_DELAY_MS, TooltipManager

import app.game
from app.game import Game
from app.key_bindings import SAVE_KEY, KeyBindings
from app.key_caps import cap_for
from gameplay.towers import PLANE_TYPE, TowerFactory
from ui.hud_slide import SLIDE_MS
from ui.hud_tooltips import TOWER_BUTTONS
from ui.keycaps import TOOLTIP_SCALE, KeycapRenderer
from ui.obstacle_info import CLEAR_BUTTON, OBSTACLE_INFO_OBJECTS
from ui.tower_info import SELL_BUTTON, UPGRADE_BUTTON

UPGRADE_KEY, SELL_KEY = pygame.K_e, pygame.K_x
MONEY = 10_000


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])
    # The dummy driver's window never has the pointer.
    monkeypatch.setattr(TooltipManager, "mouse_focused", staticmethod(lambda: True))
    g = Game()
    g._start_new_game()
    g.towers.clear()
    g.enemies.clear()
    g.test_mouse = mouse
    g.test_ticks = fake_ticks
    g.played = []
    monkeypatch.setattr(g.audio, "play_sfx", g.played.append)
    set_money(g, MONEY)
    return g


def set_money(game, money):
    gs = game.game_state
    if gs.money > money:
        gs.decrease_money(gs.money - money)
    else:
        gs.increase_money(money - gs.money)


def add_tower(game, tower_type=2, level=1, row=8, col=8, *, select=True):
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
    if select:
        game.game_state.selected_tower = tower
        frame(game)
    return tower


def wreck(game, tower):
    tower.decrease_hp(tower.hp, game)
    assert tower.is_destroyed()
    frame(game)
    game.played.clear()
    return tower


def frame(game, ms=0):
    game.test_ticks["t"] += ms
    game.update()


def keydown(game, key, **extra):
    fields = {"key": key, "mod": 0, "unicode": "", "scancode": 0, **extra}
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, **fields))


def keyup(game, key):
    game.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0))


def tap(game, key, **extra):
    keydown(game, key, **extra)
    keyup(game, key)
    frame(game)


def panel(game):
    return game.panel_manager["game"]


def sounds(game, name):
    return game.played.count(str(game.assets.sound_path(name)))


def state(game, tower):
    return (
        tower in game.towers,
        tower.level,
        tower.hp,
        game.game_state.money,
        game.game_state.selected_tower,
    )


def assert_nothing_happens(game, tower):
    before = state(game, tower)
    game.played.clear()
    for key in (UPGRADE_KEY, SELL_KEY):
        tap(game, key)
    assert state(game, tower) == before
    assert not game.played


# ── the keys ─────────────────────────────────────────────────────────────────


def test_e_and_x_are_the_defaults(game):
    assert game.key_bindings.key_for("upgrade_tower") == UPGRADE_KEY
    assert game.key_bindings.key_for("sell_tower") == SELL_KEY


def test_e_upgrades_on_the_press_with_the_buttons_sound(game, monkeypatch):
    tower = add_tower(game)
    clicks = []
    monkeypatch.setattr(game, "play_click", clicks.append)
    price = tower.upgrade_price

    keydown(game, UPGRADE_KEY)  # no release yet

    assert tower.level == 2 and game.game_state.money == MONEY - price
    assert clicks == [panel(game)[UPGRADE_BUTTON]]
    assert game.tower_info.tower is tower
    keyup(game, UPGRADE_KEY)
    assert tower.level == 2


def test_the_panel_shows_the_new_level_at_once(game):
    tower = add_tower(game)
    title = panel(game)["tower_info_title_text"]
    before = title.text
    keydown(game, UPGRADE_KEY)  # no frame in between
    assert title.text != before
    assert str(tower.level) in title.text


def test_e_repairs_a_wreck_at_its_level(game):
    tower = wreck(game, add_tower(game, level=2))
    price = tower.repair_price

    tap(game, UPGRADE_KEY)

    assert not tower.is_destroyed() and tower.level == 2
    assert game.game_state.money == MONEY - price


def test_e_repairs_a_max_level_wreck(game):
    tower = wreck(game, add_tower(game, level=3))
    assert tower.is_max_level()
    tap(game, UPGRADE_KEY)
    assert not tower.is_destroyed()


def test_e_does_nothing_at_the_max_level(game):
    tower = add_tower(game, level=3)
    before = state(game, tower)
    game.played.clear()
    tap(game, UPGRADE_KEY)
    assert state(game, tower) == before and not game.played


@pytest.mark.parametrize("wrecked", [False, True])
def test_without_the_money_e_is_denied_and_the_counter_flashes(
    game, monkeypatch, wrecked
):
    tower = add_tower(game)
    if wrecked:
        wreck(game, tower)
    set_money(game, 0)
    flashes = []
    monkeypatch.setattr(game.hud, "flash_money", lambda: flashes.append(True))
    game.played.clear()

    tap(game, UPGRADE_KEY)

    assert tower.level == 1 and tower.is_destroyed() == wrecked
    assert sounds(game, "denied") == 1 and flashes == [True]


@pytest.mark.parametrize("wrecked", [False, True])
def test_x_sells_the_selected_tower_like_the_button(game, monkeypatch, wrecked):
    tower = add_tower(game)
    if wrecked:
        wreck(game, tower)
    sold, price = [], tower.sell_price
    monkeypatch.setattr(game.place_sell_feedback, "tower_sold", sold.append)

    keydown(game, SELL_KEY)

    assert tower not in game.towers
    assert game.game_state.money == MONEY + price
    assert game.game_state.selected_tower is None
    assert game.tower_info.tower is None and not panel(game)[SELL_BUTTON].active
    assert sold == [tower.position]


def test_one_press_sells_only_one_tower(game):
    add_tower(game, col=6, select=False)
    add_tower(game)
    keydown(game, SELL_KEY)
    frame(game, 5000)  # held
    keydown(game, SELL_KEY, repeat=True)
    assert len(game.towers) == 1


def test_a_key_repeat_does_not_act(game):
    tower = add_tower(game)
    for key in (UPGRADE_KEY, SELL_KEY):
        keydown(game, key, repeat=True)
    assert tower in game.towers and tower.level == 1


@pytest.mark.parametrize("mod", [pygame.KMOD_LCTRL, pygame.KMOD_LALT, pygame.KMOD_META])
def test_a_chord_does_not_act(game, mod):
    tower = add_tower(game)
    for key in (UPGRADE_KEY, SELL_KEY):
        tap(game, key, mod=mod)
    assert tower in game.towers and tower.level == 1


def test_nothing_happens_with_no_tower_selected(game):
    tower = add_tower(game, select=False)
    assert_nothing_happens(game, tower)


def test_nothing_happens_with_a_plane_selected(game):
    plane = add_tower(game, PLANE_TYPE)
    assert_nothing_happens(game, plane)


def test_nothing_happens_while_placing(game):
    tower = add_tower(game)
    tap(game, pygame.K_1)
    assert game.tower_controller.is_construct_mode()
    # A pick clears the selection; even with one, the keys wait.
    game.game_state.selected_tower = tower
    assert_nothing_happens(game, tower)


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_nothing_happens_behind_a_popup(game, popup):
    tower = add_tower(game)
    getattr(game, popup).open()
    frame(game)
    assert_nothing_happens(game, tower)


@pytest.mark.parametrize("page", ["main_menu", "settings"])
def test_nothing_happens_on_another_page(game, page):
    tower = add_tower(game)
    game.panel_manager.current_panel = page
    assert_nothing_happens(game, tower)


@pytest.mark.parametrize("started", [False, True])
def test_the_keys_work_paused_and_running(game, started):
    game._set_started(started)
    tower = add_tower(game)
    tap(game, UPGRADE_KEY)
    assert tower.level == 2
    tap(game, SELL_KEY)
    assert tower not in game.towers


def test_the_keys_work_with_the_hud_hidden(game):
    tower = add_tower(game)
    tap(game, pygame.K_TAB)
    frame(game, SLIDE_MS + 50)
    assert not game.hud_slide.shown
    tap(game, UPGRADE_KEY)
    assert tower.level == 2
    tap(game, SELL_KEY)
    assert tower not in game.towers


def test_the_keys_follow_a_rebind(game):
    tower = add_tower(game)
    assert game.key_bindings.rebind("upgrade_tower", pygame.K_g) is None
    assert game.key_bindings.rebind("sell_tower", pygame.K_h) is None
    assert_nothing_happens(game, tower)  # E and X are free now
    tap(game, pygame.K_g)
    assert tower.level == 2
    tap(game, pygame.K_h)
    assert tower not in game.towers


# ── Settings > KEYS ──────────────────────────────────────────────────────────


def open_keys(game):
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab("keys")
    frame(game)
    return game.settings_screen


def click(game, obj):
    pos = obj.rect.center
    game.test_mouse["pos"] = pos
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))
    frame(game)


@pytest.mark.parametrize(
    "action, key", [("upgrade_tower", pygame.K_g), ("sell_tower", pygame.K_h)]
)
def test_a_click_on_a_row_rebinds_and_saves(game, action, key):
    screen = open_keys(game)
    click(game, game.panel_manager["settings"][f"{action}_row"])
    assert screen.rebinder.waiting == action
    tap(game, key)
    assert game.key_bindings.key_for(action) == key
    assert game.settings_store.load()[SAVE_KEY][action] == pygame.key.name(key)


@pytest.mark.parametrize("swap", [True, False])
def test_a_key_in_use_asks_before_the_swap(game, swap):
    screen = open_keys(game)
    click(game, game.panel_manager["settings"]["sell_tower_row"])
    tap(game, UPGRADE_KEY)
    assert screen.rebinder.question is not None
    question = game.panel_manager["settings"]["keys_dialog_used_text"].text
    assert "UPGRADE / REPAIR" in question
    name = "keys_dialog_yes" if swap else "keys_dialog_no"
    click(game, game.panel_manager["settings"][name])
    keys = [game.key_bindings.key_for(a) for a in ("upgrade_tower", "sell_tower")]
    assert keys == ([SELL_KEY, UPGRADE_KEY] if swap else [UPGRADE_KEY, SELL_KEY])


# ── settings files saved before these keys ───────────────────────────────────


def old_bindings(*missing, **changes):
    data = KeyBindings().to_dict()
    later = ("upgrade_tower", "sell_tower", "game_speed", "pause_after_round")
    for name in (*later, *missing):
        del data[name]
    return {**data, **changes}


def loaded(entry):
    bindings = KeyBindings()
    assert bindings.load(entry), entry
    saved = bindings.to_dict()
    assert len(set(saved.values())) == len(saved), saved
    return saved


def test_an_old_file_gets_e_and_x(game):
    saved = loaded(old_bindings(upgrade_planes="i"))
    assert (saved["upgrade_tower"], saved["sell_tower"]) == ("e", "x")
    assert saved["upgrade_planes"] == "i"


@pytest.mark.parametrize(
    "changes, upgrade, sell",
    [
        ({"upgrade_planes": "e"}, "t", "x"),
        ({"upgrade_planes": "x"}, "e", "t"),
        ({"upgrade_planes": "e", "move_up": "x"}, "t", "y"),
        (
            {"move_up": "x", "move_down": "e", "move_left": "t"},
            "y",
            "g",
        ),  # f: a default
    ],
)
def test_an_old_file_that_uses_e_or_x_keeps_the_players_keys(
    game, changes, upgrade, sell
):
    saved = loaded(old_bindings(**changes))
    assert {name: saved[name] for name in changes} == changes
    assert (saved["upgrade_tower"], saved["sell_tower"]) == (upgrade, sell)


@pytest.mark.parametrize(
    "changes",
    [
        {"upgrade_planes": "r"},
        {"upgrade_planes": "r", "move_up": "t", "move_down": "y"},
        {"upgrade_planes": "r", "move_up": "e"},
        {"upgrade_planes": "r", "move_up": "x", "move_down": "e"},
        # Every spare before E and X is taken.
        {
            "upgrade_planes": "r",
            "move_up": "t",
            "move_down": "y",
            "move_left": "f",
            "move_right": "g",
            "start_pause": "h",
            "keep_placing": "v",
            "hide_hud": "b",
            "tower_1": "n",
            "tower_2": "q",
        },
    ],
)
def test_several_later_actions_missing_at_once_never_share_a_key(game, changes):
    saved = loaded(old_bindings("repair_all", **changes))
    assert {name: saved[name] for name in changes} == changes
    # A free default is left for its own action.
    used = set(changes.values())
    for name, default in (("upgrade_tower", "e"), ("sell_tower", "x")):
        if default not in used:
            assert saved[name] == default
    assert saved["repair_all"] not in ("e", "x")


# ── the panel buttons' tooltips ──────────────────────────────────────────────


def hover(game, name, ms=DEFAULT_DELAY_MS):
    game.test_mouse["pos"] = (0, 0)
    frame(game)
    game.test_mouse["pos"] = panel(game)[name].rect.center
    frame(game)
    frame(game, ms)


def shown(game):
    return game.hud_tooltips.current


def tip(game):
    return game.hud_tooltips.tooltips[shown(game)]


def key_picture(game, key):
    renderer = KeycapRenderer(
        str(game.assets.font_path("fira_sans_bold")), TOOLTIP_SCALE * game.ui_scale
    )
    return pygame.image.tobytes(renderer.render(cap_for(key, locked=False)), "RGBA")


@pytest.mark.parametrize(
    "language, upgrade, repair, sell",
    [("en", "UPGRADE", "REPAIR", "SELL"), ("tr", "GELİŞTİR", "ONAR", "SAT")],
)
def test_the_buttons_have_a_tooltip_with_name_and_key(
    game, language, upgrade, repair, sell
):
    game.set_language(language)
    tower = add_tower(game)
    cases = [(UPGRADE_BUTTON, upgrade, UPGRADE_KEY), (SELL_BUTTON, sell, SELL_KEY)]
    for name, text, key in cases:
        hover(game, name)
        assert shown(game) == name and tip(game).text == text
        assert pygame.image.tobytes(tip(game).key_icon, "RGBA") == key_picture(
            game, key
        )
        game.draw()
    wreck(game, tower)
    hover(game, UPGRADE_BUTTON)
    assert tip(game).text == repair


def test_the_tooltip_waits_the_same_delay(game):
    add_tower(game)
    hover(game, SELL_BUTTON, DEFAULT_DELAY_MS - 1)
    assert shown(game) is None
    frame(game, 1)
    assert shown(game) == SELL_BUTTON


def test_the_tooltips_key_follows_a_rebind(game):
    add_tower(game)
    hover(game, SELL_BUTTON)
    game.key_bindings.rebind("sell_tower", pygame.K_h)
    frame(game)
    assert pygame.image.tobytes(tip(game).key_icon, "RGBA") == key_picture(
        game, pygame.K_h
    )


def test_max_has_no_tooltip_also_right_after_the_last_upgrade(game):
    tower = add_tower(game, level=2)
    hover(game, UPGRADE_BUTTON)
    assert shown(game) == UPGRADE_BUTTON
    tap(game, UPGRADE_KEY)
    assert tower.is_max_level() and shown(game) is None
    hover(game, UPGRADE_BUTTON)
    assert shown(game) is None
    hover(game, SELL_BUTTON)
    assert shown(game) == SELL_BUTTON


@pytest.mark.parametrize(
    "hide", ["sale", "deselect", "plane", "tab", "placing", "popup"]
)
def test_the_tooltip_goes_with_its_button(game, hide):
    add_tower(game)
    hover(game, SELL_BUTTON)
    assert shown(game) == SELL_BUTTON
    if hide == "sale":
        tap(game, SELL_KEY)
    elif hide == "deselect":
        game.game_state.selected_tower = None
    elif hide == "plane":
        add_tower(game, PLANE_TYPE)
    elif hide == "tab":
        tap(game, pygame.K_TAB)
    elif hide == "placing":
        tap(game, pygame.K_1)
    else:
        game.pause_panel.open()
    frame(game)
    assert shown(game) is None
    frame(game, SLIDE_MS + DEFAULT_DELAY_MS)
    assert shown(game) is None


@pytest.mark.parametrize(
    "size", [(2560, 1440), (1920, 1080), (1280, 720), (960, 540), (640, 360)]
)
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_tooltip_covers_neither_panel_nor_screen_edge(game, size, language):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)
    game.set_language(language)
    tower = add_tower(game)
    screen = pygame.Rect((0, 0), size)
    for step in (80, 100, 125):
        game._set_ui_scale(step)
        for wrecked in (False, True):
            tower.hp = 0 if wrecked else tower.max_hp
            frame(game)
            for name in TOWER_BUTTONS:
                hover(game, name)
                where = (step, wrecked, name)
                assert shown(game) == name, where
                rect = tip(game).rect
                assert screen.contains(rect), where
                for other in ("tower_info_bg", "tower_info_actions_bg"):
                    assert not rect.colliderect(panel(game)[other].rect), where


# ── a key while the mouse is held on a panel button ──────────────────────────


def mouse(game, kind, name):
    pos = panel(game)[name].rect.center
    game.test_mouse["pos"] = pos
    game.mouse.position = pos
    game.handle_event(pygame.event.Event(kind, button=1, pos=pos))


@pytest.mark.parametrize("wrecked", [False, True])
def test_a_key_ends_the_press_held_on_the_upgrade_button(game, wrecked):
    tower = add_tower(game)
    if wrecked:
        wreck(game, tower)
    price = tower.repair_price if wrecked else tower.upgrade_price
    level = 1 if wrecked else 2

    mouse(game, pygame.MOUSEBUTTONDOWN, UPGRADE_BUTTON)
    tap(game, UPGRADE_KEY)
    mouse(game, pygame.MOUSEBUTTONUP, UPGRADE_BUTTON)
    frame(game)

    assert not tower.is_destroyed() and tower.level == level
    assert game.game_state.money == MONEY - price


@pytest.mark.parametrize("key", [UPGRADE_KEY, SELL_KEY])
def test_a_key_ends_the_press_held_on_the_sell_button(game, key):
    tower = add_tower(game)
    spent = tower.upgrade_price if key == UPGRADE_KEY else -tower.sell_price

    mouse(game, pygame.MOUSEBUTTONDOWN, SELL_BUTTON)
    tap(game, key)
    mouse(game, pygame.MOUSEBUTTONUP, SELL_BUTTON)
    frame(game)

    assert (tower in game.towers) == (key == UPGRADE_KEY)
    assert game.game_state.money == MONEY - spent


@pytest.mark.parametrize("name", TOWER_BUTTONS)
def test_a_click_after_the_cut_off_press_works(game, name):
    tower = add_tower(game)
    mouse(game, pygame.MOUSEBUTTONDOWN, name)
    tap(game, UPGRADE_KEY)
    mouse(game, pygame.MOUSEBUTTONUP, name)

    mouse(game, pygame.MOUSEBUTTONDOWN, name)
    mouse(game, pygame.MOUSEBUTTONUP, name)

    if name == SELL_BUTTON:
        assert tower not in game.towers
    else:
        assert tower.level == 3


# ── with a map obstacle selected (#20) ───────────────────────────────────────


def select_obstacle(game):
    """Selects a bush by a real click on it."""
    obstacle = next(
        o for o in game.tilemap.obstacles if o.kind and o.kind.name == "bush"
    )
    game.camera.center_on(Vector2(obstacle.bounds.center))
    point = game.camera.world_to_screen(obstacle.bounds.center)
    pos = (int(point.x), int(point.y))
    game.test_mouse["pos"] = pos
    game.mouse.position = pos
    frame(game)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))
    frame(game, SLIDE_MS + 50)
    assert game.game_state.selected_obstacle is obstacle
    return obstacle


def test_e_and_x_do_nothing_with_an_obstacle_selected(game):
    tower = add_tower(game, select=False)
    obstacle = select_obstacle(game)
    game.played.clear()

    for key in (UPGRADE_KEY, SELL_KEY):
        tap(game, key)

    assert game.game_state.selected_obstacle is obstacle
    assert game.game_state.money == MONEY
    assert tower in game.towers and tower.level == 1
    assert not game.played


@pytest.mark.parametrize("key", [UPGRADE_KEY, SELL_KEY])
def test_a_key_leaves_the_press_held_on_clear_alone(game, key):
    obstacle = select_obstacle(game)

    mouse(game, pygame.MOUSEBUTTONDOWN, CLEAR_BUTTON)
    tap(game, key)
    mouse(game, pygame.MOUSEBUTTONUP, CLEAR_BUTTON)
    mouse(game, pygame.MOUSEBUTTONUP, CLEAR_BUTTON)  # a stray second release
    frame(game)

    assert obstacle not in game.tilemap.obstacles
    assert game.game_state.money == MONEY - obstacle.kind.price


def test_the_obstacle_panel_and_the_tower_tooltips_never_show_together(game):
    add_tower(game)
    hover(game, SELL_BUTTON)
    assert shown(game) == SELL_BUTTON

    select_obstacle(game)

    assert shown(game) is None
    assert all(panel(game)[name].active for name in OBSTACLE_INFO_OBJECTS)
    for name in (*TOWER_BUTTONS, CLEAR_BUTTON):
        hover(game, name)
        assert shown(game) is None, name
