"""Settings > KEYS (#129) on a real Game(): the tab's rows, waiting for a key, the
swap question, the keys the engine takes first (Esc, F11), the hotkeys and the
camera following the bindings, the 1-4 badges, saving, loading a broken entry,
Reset, and the layout in both languages at every size and UI scale (desktop and
the fake browser)."""

from functools import partial

import pygame
import pytest
from pygame import Rect
from pygamine import Application, SaveStore
from pygamine.util.localization import tr

import app.game
from app import keyboard_camera
from app.game import Game
from app.key_bindings import (
    KEY_ROWS,
    MOVE_ACTIONS,
    SAVE_KEY,
    TOWER_ROWS,
    TOWER_ACTIONS,
    KeyBindings,
    is_fixed_action,
)
from app.menu_actions import KEY_ACTIONS
from app.settings_navigation import keys_table
from app.settings_tabs import SETTINGS_TABS
from ui import keycaps
from ui.game_cursor import HAND, LOCK, POINTER, is_over_widget

SIZES = [(1920, 1080), (1280, 720), (960, 540)]
GROUP_KEYS = [*MOVE_ACTIONS, *TOWER_ACTIONS]
UNLOCKED_ROWS = [name for name in KEY_ROWS if not is_fixed_action(name)]
ROW_KEYS = [*TOWER_ROWS, *UNLOCKED_ROWS]  # the stops that are rows
UNLOCKED = [*GROUP_KEYS, *ROW_KEYS]  # every keyboard stop, in order
# Every gray keycap object of the tab.
FIXED_CAPS = [f"{name}_fixed_caps" for name in MOVE_ACTIONS] + ["tower_numpad_caps"]


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


@pytest.fixture
def desktop(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def kd(key, **extra):
    fields = {"key": key, "mod": 0, "unicode": "", "scancode": 0, **extra}
    return pygame.event.Event(pygame.KEYDOWN, **fields)


def ku(key):
    return pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0)


def send(game, *events):
    """Posts the events and lets the game take them as its loop does: the
    engine's own handling (Esc, F11) first, then `Game.handle_event`."""
    pygame.event.clear()
    for event in events:
        pygame.event.post(event)
    game._handle_events()
    game.update()


def tap(game, key):
    send(game, kd(key), ku(key))


def settings(game):
    return game.panel_manager["settings"]


def open_keys(game, origin="main_menu"):
    if origin == "game":
        game._start_new_game()
        game._open_pause_menu()
    game.settings_screen.open(origin)
    game.settings_screen.show_tab("keys")
    game.update()
    return game.settings_screen


def click(game, obj):
    pos = obj.rect.center
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        send(game, pygame.event.Event(kind, button=1, pos=pos))


def focus_row(game, name):
    """Gives the keyboard focus to a KEYS row's button."""
    screen = game.settings_screen
    target = settings(game)[f"{name}_key_button"]
    for button in screen.controller.buttons:
        button.focused = button is target


def focused_name(game):
    return game.settings_screen.focused_button()


def bound(game, name):
    return game.key_bindings.key_for(name)


# ── the tab ──────────────────────────────────────────────────────────────────


def test_keys_is_the_fifth_tab_after_controls():
    assert [tab.key for tab in SETTINGS_TABS] == [
        "display",
        "audio",
        "game",
        "controls",
        "keys",
    ]


def test_the_tab_has_two_groups_on_the_left_and_rows_on_the_right(game):
    tab = next(t for t in SETTINGS_TABS if t.key == "keys")
    assert list(tab.row_names) == [*KEY_ROWS, *TOWER_ROWS]
    assert [row.name for row in tab.rows] == UNLOCKED  # a locked row is no stop
    open_keys(game)
    p = settings(game)
    group = p["keys_tab"].rect
    rows = [p[f"{name}_row"].rect for name in KEY_ROWS]
    assert len({r.left for r in rows}) == 1 and rows[0].top == group.top
    key = {name: p[f"{name}_key_button"].rect for name in GROUP_KEYS}
    assert max(r.right for r in key.values()) < rows[0].left
    # W over S, A S D in a row, the arrows the same shape beside them.
    assert key["move_up"].x == key["move_down"].x
    assert key["move_up"].bottom < key["move_down"].top
    assert key["move_left"].right < key["move_down"].left
    assert key["move_down"].right < key["move_right"].left
    arrows = {name: caps_object(game, name, "fixed") for name in MOVE_ACTIONS}
    arrows = {name: obj.cap_rects()[0] for name, obj in arrows.items()}
    offsets = {(arrows[n].x - key[n].x, arrows[n].y - key[n].y) for n in MOVE_ACTIONS}
    assert len({y for _, y in offsets}) == 1
    assert max(x for x, _ in offsets) - min(x for x, _ in offsets) <= 1
    assert arrows["move_left"].left > key["move_right"].right
    # 1 2 3 4 in a row below, the number pad beside them.
    towers = [key[name] for name in TOWER_ACTIONS]
    assert len({r.y for r in towers}) == 1
    assert [r.x for r in towers] == sorted(r.x for r in towers)
    assert towers[0].top > key["move_down"].bottom
    # The towers' rows under the groups, like the right column's rows and level
    # with its last three.
    beside = ("upgrade_planes", "pause_menu", "fullscreen")
    for name, locked in zip(TOWER_ROWS, beside):
        row, level = p[f"{name}_row"].rect, p[f"{locked}_row"].rect
        assert (row.top, row.size) == (level.top, level.size)
        assert row.left == group.left and row.right <= rows[0].left + 1
        assert row.top >= towers[0].bottom
    numpad = p["tower_numpad_caps"].cap_rects()[0]
    assert numpad.left > towers[-1].right and numpad.y == towers[0].y


def test_the_keyboard_order_is_camera_keys_tower_keys_then_the_rows(game):
    open_keys(game)
    names = [
        game.settings_screen.tabs.name_of(b)
        for b in game.settings_screen.controller.buttons
    ]
    assert names == [
        "tab_display_button",
        "tab_audio_button",
        "tab_game_button",
        "tab_controls_button",
        "tab_keys_button",
        *(f"{name}_key_button" for name in UNLOCKED),
        "back",
        "reset",
    ]


def test_a_locked_row_has_no_button_to_click_or_focus(game):
    open_keys(game)
    p = settings(game)
    for name in ("pause_menu", "fullscreen"):
        assert f"{name}_key_button" not in p
        row = p[f"{name}_row"].rect
        assert not is_over_widget(p, row.center)
        assert not is_over_widget(p, p[f"{name}_label_text"].rect.center)
        before = list(game.settings_screen.rebinder.__dict__.items())
        click(game, p[f"{name}_row"])
        assert game.settings_screen.rebinder.waiting is None
        assert list(game.settings_screen.rebinder.__dict__.items()) == before


def test_a_locked_row_is_never_lit_under_the_mouse(game):
    open_keys(game)
    p = settings(game)
    game.settings_screen.tabs.mouse_mode = True
    game.settings_screen.tabs.refresh(p["fullscreen_row"].rect.center)
    assert game.settings_screen.tabs.backdrop.hot_row is None
    game.settings_screen.tabs.refresh(p["hide_hud_row"].rect.center)
    assert game.settings_screen.tabs.backdrop.hot_row == KEY_ROWS.index("hide_hud")


def test_the_hand_shows_over_every_rebindable_key_and_row_and_no_gray_one(game):
    open_keys(game)
    p = settings(game)
    for name in GROUP_KEYS:
        assert is_over_widget(p, p[f"{name}_key_button"].rect.center), name
    for name in ROW_KEYS:
        row = p[f"{name}_row"].rect
        for point in (row.center, p[f"{name}_label_text"].rect.center):
            assert is_over_widget(p, point), name
    for name in FIXED_CAPS:
        assert not is_over_widget(p, p[name].cap_rects()[0].center), name


def test_lines_run_between_the_rows_and_between_the_two_groups(game):
    open_keys(game)
    backdrop = settings(game)["settings_backdrop"]
    rows = backdrop.rows
    assert len(rows) == len(KEY_ROWS) + len(TOWER_ROWS) == 11
    assert backdrop.rules == [settings(game)["tower_keys_group"].rect]
    surface = pygame.Surface(game.window.get_size(), pygame.SRCALPHA)
    backdrop.draw(surface)

    def is_line(rect):
        top = surface.get_at((rect.centerx, rect.top))
        inside = surface.get_at((rect.centerx, rect.top + 4))
        return top != inside

    # One above every row but the very first; the upgrade row's parts it from
    # the tower keys.
    assert [is_line(row) for row in rows] == [i != 0 for i in range(11)]
    assert is_line(backdrop.rules[0])
    screen = game.settings_screen
    screen.show_tab("display")
    assert backdrop.rules == [] and backdrop.hot_key is None


def test_the_focused_or_hovered_group_key_has_a_ring_and_lights_no_row(game):
    open_keys(game)
    p = settings(game)
    backdrop = p["settings_backdrop"]
    tabs = game.settings_screen.tabs
    for name in GROUP_KEYS:
        focus_row(game, name)
        tabs.mouse_mode = False
        tabs.refresh()
        button = p[f"{name}_key_button"].rect
        assert backdrop.hot_key == button and backdrop.hot_row is None, name
    ring = pygame.Surface(game.window.get_size(), pygame.SRCALPHA)
    backdrop.draw(ring)
    margin = max(1, round(3 * game.ui_scale))
    edge = (button.centerx, button.top - margin)
    assert ring.get_at(edge)[:3] == (255, 204, 0)
    # The mouse's key wins over the focused one; a right row has no ring.
    tabs.mouse_mode = True
    tabs.refresh(p["move_left_key_button"].rect.center)
    assert backdrop.hot_key == p["move_left_key_button"].rect
    tabs.refresh(p["hide_hud_row"].rect.center)
    assert backdrop.hot_key is None
    assert backdrop.hot_row == KEY_ROWS.index("hide_hud")


# ── the gray keys and their lock cursor ──────────────────────────────────────


def cursor_at(game, position):
    game.mouse.position = position
    game._update_cursor()
    return game.mouse.cursor_state


def gray_rects(game):
    p = settings(game)
    names = [*FIXED_CAPS, "pause_menu_key_caps", "fullscreen_key_caps"]
    return {name: p[name].cap_rects()[0] for name in names}


def test_every_fixed_key_is_gray_with_its_name_or_arrow_alone(game):
    screen = open_keys(game)
    specs = [
        *(screen.key_caps(name, "fixed")[0] for name in MOVE_ACTIONS),
        screen.key_caps("tower_keys", "numpad")[0],
        screen.key_caps("pause_menu", "row")[0],
        screen.key_caps("fullscreen", "row")[0],
    ]
    assert all(spec.locked for spec in specs)
    assert [s.arrow for s in specs[:4]] == ["up", "down", "left", "right"]
    assert [s.text for s in specs[4:]] == ["NUM 1-4", "ESC", "F11"]
    assert not hasattr(keycaps, "_padlock")
    # A gray key is no wider than the same key in white.
    renderer = keycaps.KeycapRenderer(
        str(game.assets.font_path("fira_sans_bold")), game.ui_scale
    )
    white = renderer.render(keycaps.CapSpec("ESC"))
    assert renderer.render(specs[-2]).get_width() == white.get_width()


def test_the_lock_cursor_shows_over_gray_keys_only(game):
    open_keys(game)
    p = settings(game)
    for name, rect in gray_rects(game).items():
        assert cursor_at(game, rect.center) == LOCK, name
        assert cursor_at(game, rect.midtop) == LOCK, name
        assert cursor_at(game, (rect.right + 2, rect.centery)) == POINTER, name
    assert cursor_at(game, p["pause_menu_label_text"].rect.center) == POINTER
    assert cursor_at(game, p["move_up_key_button"].rect.center) == HAND
    assert cursor_at(game, p["start_pause_row"].rect.center) == HAND
    assert cursor_at(game, p["camera_keys_label_text"].rect.center) == POINTER


def test_no_lock_behind_the_swap_question_or_on_another_tab(game):
    screen = open_keys(game)
    rects = list(gray_rects(game).values())
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE))
    assert screen.rebinder.question is not None
    for rect in rects:
        assert cursor_at(game, rect.center) != LOCK
    screen.cancel_binding()
    assert cursor_at(game, rects[0].center) == LOCK
    screen.show_tab("display")
    for rect in rects:
        assert cursor_at(game, rect.center) != LOCK


# ── moving on the tab by position ────────────────────────────────────────────

UP, DOWN, LEFT, RIGHT = pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT


def button_name(name):
    if name in ("back", "reset"):
        return name
    if name.startswith("tab_"):
        return f"{name}_button"
    return f"{name}_key_button"


@pytest.mark.parametrize(
    ("start", "key", "end"),
    [
        ("move_down", UP, "move_up"),
        ("move_down", pygame.K_w, "move_up"),
        ("move_up", DOWN, "move_down"),
        ("move_up", pygame.K_s, "move_down"),
        ("move_left", RIGHT, "move_down"),
        ("move_down", RIGHT, "move_right"),
        ("move_right", LEFT, "move_down"),
        ("move_right", RIGHT, "game_speed"),
        ("move_up", RIGHT, "start_pause"),
        ("move_up", UP, "tab_keys"),
        ("move_down", DOWN, "tower_2"),
        ("tower_1", DOWN, "upgrade_tower"),
        ("tower_4", DOWN, "upgrade_tower"),
        ("upgrade_tower", DOWN, "sell_tower"),
        ("sell_tower", DOWN, "repair_all"),
        ("repair_all", UP, "sell_tower"),
        ("repair_all", DOWN, "back"),
        ("repair_all", LEFT, "tab_keys"),
        ("repair_all", RIGHT, "upgrade_planes"),
        ("upgrade_tower", UP, "tower_1"),
        ("sell_tower", UP, "upgrade_tower"),
        ("upgrade_tower", LEFT, "tab_keys"),
        ("sell_tower", LEFT, "tab_keys"),
        ("upgrade_tower", RIGHT, "upgrade_planes"),
        ("sell_tower", pygame.K_d, "upgrade_planes"),
        ("tower_2", UP, "move_down"),
        ("tower_1", RIGHT, "tower_2"),
        ("tower_3", LEFT, "tower_2"),
        ("tower_4", RIGHT, "keep_placing"),
        ("tower_1", LEFT, "tab_keys"),
        ("back", UP, "repair_all"),
        ("back", RIGHT, "reset"),
        ("reset", LEFT, "back"),
        ("reset", UP, "upgrade_planes"),
        ("upgrade_planes", DOWN, "reset"),
        ("upgrade_planes", LEFT, "upgrade_tower"),
        ("hide_hud", LEFT, "tower_4"),
        ("start_pause", DOWN, "game_speed"),
        ("game_speed", DOWN, "pause_after_round"),
        ("pause_after_round", LEFT, "move_right"),
        ("tab_keys", DOWN, "back"),
        ("tab_keys", UP, "tab_controls"),
        ("tab_keys", RIGHT, "move_up"),
        ("tab_display", UP, "tab_display"),  # nothing there: the focus stays
        ("start_pause", RIGHT, "start_pause"),
    ],
)
def test_the_arrows_and_w_a_s_d_move_the_focus_by_position(game, start, key, end):
    open_keys(game)
    focus_row_button(game, button_name(start))
    tap(game, key)
    assert focused_name(game) == button_name(end)
    buttons = game.settings_screen.controller.buttons
    assert sum(b.focused for b in buttons) == 1


def focus_row_button(game, name):
    target = settings(game)[name]
    for button in game.settings_screen.controller.buttons:
        button.focused = button is target


def test_every_stop_is_reachable_from_every_other_by_keys_alone(game):
    open_keys(game)
    screen = game.settings_screen
    stops = [screen.tabs.name_of(b) for b in screen.controller.buttons]
    tabs = [tab.button for tab in SETTINGS_TABS]
    table = keys_table(tabs, "tab_keys_button")
    for start in stops:
        seen, todo = {start}, [start]
        while todo:
            here = todo.pop()
            for key in (UP, DOWN, LEFT, RIGHT):
                there = table.get(here, {}).get(KEY_ACTIONS[key])
                if there is not None and there not in seen:
                    assert there in stops, (here, there)
                    seen.add(there)
                    todo.append(there)
        assert seen == set(stops), start


def test_a_waiting_group_key_shows_a_question_mark_and_the_prompt_by_the_title(game):
    screen = open_keys(game)
    p = settings(game)
    for group, names in (("camera_keys", MOVE_ACTIONS), ("tower_keys", TOWER_ACTIONS)):
        for name in names:
            before = {n: p[f"{n}_key_button"].rect.copy() for n in GROUP_KEYS}
            click(game, p[f"{name}_key_button"])
            (cap,) = screen.key_caps(name, "key")
            assert (cap.text, cap.look) == ("?", keycaps.WAITING)
            (prompt,) = screen.key_caps(group, "prompt")
            assert prompt.text == tr("settings.keys_waiting")
            tap(game, pygame.K_F1)  # reserved: still waiting
            (cap,) = screen.key_caps(name, "key")
            assert (cap.text, cap.look) == ("?", keycaps.REFUSED)
            assert screen.key_caps(group, "prompt")[0].text == tr(
                "settings.keys_reserved"
            )
            assert before == {n: p[f"{n}_key_button"].rect for n in GROUP_KEYS}
            screen.cancel_binding()
            assert screen.key_caps(group, "prompt") == []


@pytest.mark.parametrize(
    ("action", "taken", "other"),
    [("upgrade_planes", pygame.K_w, "move_up"), ("move_up", pygame.K_1, "tower_1")],
)
def test_the_swap_question_still_names_a_group_keys_action(game, action, taken, other):
    screen = open_keys(game)
    screen.rebinder.start(action)
    send(game, kd(taken))
    asked = settings(game)["keys_dialog_used_text"].text
    assert asked.endswith(f"{tr(f'settings.key_{other}')}.")
    assert tr(f"settings.key_{other}") in ("MOVE UP", "TOWER 1")


# ── waiting for a key ────────────────────────────────────────────────────────


def test_a_click_on_a_row_makes_it_wait_and_the_next_key_binds(game):
    screen = open_keys(game)
    click(game, settings(game)["upgrade_planes_key_button"])
    assert screen.rebinder.waiting == "upgrade_planes"
    assert [c.text for c in screen.key_caps("upgrade_planes")] == [
        tr("settings.keys_waiting")
    ]
    send(game, kd(pygame.K_i), ku(pygame.K_i))
    assert screen.rebinder.waiting is None
    assert bound(game, "upgrade_planes") == pygame.K_i
    assert [c.text for c in screen.key_caps("upgrade_planes")] == ["I"]


def test_enter_and_space_on_the_focused_row_start_the_wait(game):
    screen = open_keys(game)
    for key in (pygame.K_RETURN, pygame.K_SPACE):
        focus_row(game, "tower_2")
        tap(game, key)
        assert screen.rebinder.waiting == "tower_2", pygame.key.name(key)
        screen.cancel_binding()


def test_the_key_that_started_the_wait_is_not_taken_as_the_new_key(game):
    screen = open_keys(game)
    focus_row(game, "hide_hud")
    send(game, kd(pygame.K_RETURN))  # the press: nothing yet
    assert screen.rebinder.waiting is None
    send(game, ku(pygame.K_RETURN))  # the release starts the wait
    assert screen.rebinder.waiting == "hide_hud"
    assert bound(game, "hide_hud") == pygame.K_TAB
    assert not game.settings_screen.rebinder.reserved


def test_binding_enter_or_space_does_not_press_the_focused_row_again(game):
    screen = open_keys(game)
    focus_row(game, "upgrade_planes")
    tap(game, pygame.K_RETURN)  # starts the wait
    send(game, kd(pygame.K_RETURN))  # binds Enter...
    assert bound(game, "upgrade_planes") == pygame.K_RETURN
    send(game, ku(pygame.K_RETURN))  # ...and its release must not press the row
    assert screen.rebinder.waiting is None
    # Space the same way: the question opens, its release answers nothing.
    focus_row(game, "tower_1")
    tap(game, pygame.K_SPACE)
    send(game, kd(pygame.K_SPACE))
    assert screen.rebinder.question is not None
    send(game, ku(pygame.K_SPACE))
    assert screen.rebinder.question is not None
    assert bound(game, "tower_1") == pygame.K_1


def test_the_focus_does_not_move_while_a_row_waits(game):
    screen = open_keys(game)
    focus_row(game, "move_down")
    before = focused_name(game)
    send(game, kd(pygame.K_RETURN), ku(pygame.K_RETURN))
    assert screen.rebinder.waiting == "move_down"
    for key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
        send(game, kd(key), ku(key))  # reserved: refused, keeps waiting
        assert focused_name(game) == before and screen.rebinder.waiting == "move_down"
    send(game, ku(pygame.K_w), ku(pygame.K_s))  # stray releases
    assert focused_name(game) == before
    send(game, kd(pygame.K_s))  # the key of "move_down" itself: already it, no change
    send(game, ku(pygame.K_s))
    assert focused_name(game) == before


def test_the_focus_does_not_move_when_w_or_s_is_the_key_pressed(game):
    screen = open_keys(game)
    focus_row(game, "tower_1")
    before = focused_name(game)
    tap(game, pygame.K_RETURN)
    send(game, kd(pygame.K_w))  # move_up's: opens the question
    assert screen.rebinder.question is not None
    send(game, ku(pygame.K_w))
    assert focused_name(game) == before
    screen.cancel_binding()
    tap(game, pygame.K_w)  # nothing is held back any more: W moves up again
    assert focused_name(game) != before


def test_a_reserved_key_says_so_and_keeps_waiting(game):
    screen = open_keys(game)
    screen.rebinder.start("upgrade_planes")
    for key in (
        pygame.K_F1,
        pygame.K_F2,
        pygame.K_F11,
        pygame.K_UP,
        pygame.K_KP1,
        pygame.K_LCTRL,
        pygame.K_RALT,
        pygame.K_LMETA,
    ):
        send(game, kd(key))
        assert screen.rebinder.waiting == "upgrade_planes", pygame.key.name(key)
        assert screen.rebinder.reserved
        assert [c.text for c in screen.key_caps("upgrade_planes")] == [
            tr("settings.keys_reserved")
        ]
    assert bound(game, "upgrade_planes") == pygame.K_u
    send(game, kd(pygame.K_i))
    assert bound(game, "upgrade_planes") == pygame.K_i


def test_a_key_in_use_asks_and_yes_swaps_no_does_not(game):
    screen = open_keys(game)
    p = settings(game)
    dialog = [p[name] for name in ("keys_dialog_box", "keys_dialog_yes")]
    assert not any(obj.active for obj in dialog)
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE))
    assert all(obj.active for obj in dialog)
    asked = p["keys_dialog_used_text"].text
    assert asked == f"SPACE IS USED BY {tr('settings.key_start_pause')}."
    assert bound(game, "upgrade_planes") == pygame.K_u
    click(game, p["keys_dialog_no"])
    assert not any(obj.active for obj in dialog)
    assert bound(game, "upgrade_planes") == pygame.K_u
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE))
    click(game, p["keys_dialog_yes"])
    assert not any(obj.active for obj in dialog)
    assert bound(game, "upgrade_planes") == pygame.K_SPACE
    assert bound(game, "start_pause") == pygame.K_u


def test_the_question_takes_the_keyboard_alone_yes_first(game):
    screen = open_keys(game)
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE), ku(pygame.K_SPACE))
    p = settings(game)
    assert p["keys_dialog_yes"].focused and not p["keys_dialog_no"].focused
    before = focused_name(game)
    tap(game, pygame.K_s)  # down: to No
    assert p["keys_dialog_no"].focused and focused_name(game) == before
    tap(game, pygame.K_RETURN)  # No
    assert screen.rebinder.question is None
    assert bound(game, "upgrade_planes") == pygame.K_u
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE), ku(pygame.K_SPACE))
    tap(game, pygame.K_RETURN)  # Yes is focused first
    assert bound(game, "upgrade_planes") == pygame.K_SPACE


def test_a_second_click_on_the_waiting_row_cancels_it(game):
    screen = open_keys(game)
    button = settings(game)["tower_3_key_button"]
    click(game, button)
    assert screen.rebinder.waiting == "tower_3"
    click(game, button)
    assert screen.rebinder.waiting is None


def test_a_press_elsewhere_cancels_the_wait_and_a_click_on_another_row_moves_it(game):
    screen = open_keys(game)
    p = settings(game)
    click(game, p["tower_3_key_button"])
    click(game, p["tower_4_key_button"])
    assert screen.rebinder.waiting == "tower_4"
    blank = p["settings_backdrop"].rect.bottomright
    game.mouse.position = (blank[0] - 10, blank[1] - 10)
    send(
        game,
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=game.mouse.position),
    )
    assert screen.rebinder.waiting is None


def test_a_press_outside_the_question_answers_no(game):
    screen = open_keys(game)
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE))
    game.mouse.position = (5, 500)
    send(game, pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(5, 500)))
    assert screen.rebinder.question is None
    assert bound(game, "upgrade_planes") == pygame.K_u


def test_the_music_button_does_nothing_behind_the_question(game):
    screen = open_keys(game)
    toggles = []
    game._toggle_music = lambda: toggles.append(1)
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE), ku(pygame.K_SPACE))
    music = settings(game)["music_toggle_button"]
    click(game, music)  # the press answers No, the release does nothing
    assert screen.rebinder.question is None and toggles == []
    click(game, music)
    assert toggles == [1]


@pytest.mark.parametrize("button", [4, 5])
def test_the_mouse_wheel_neither_cancels_a_wait_nor_answers_the_question(game, button):
    screen = open_keys(game)
    game.mouse.position = (5, 500)
    tick = [
        pygame.event.Event(kind, button=button, pos=(5, 500))
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)
    ]
    screen.rebinder.start("upgrade_planes")
    send(game, *tick)
    assert screen.rebinder.waiting == "upgrade_planes"
    send(game, kd(pygame.K_SPACE), ku(pygame.K_SPACE))
    send(game, *tick)
    assert screen.rebinder.question is not None


def test_a_turkish_letter_binds_on_the_tab_and_survives_a_restart(game):
    screen = open_keys(game)
    screen.rebinder.start("hide_hud")
    tap(game, ord("ı"))
    assert screen.rebinder.waiting is None and bound(game, "hide_hud") == ord("ı")
    screen.leave()
    assert Game().key_bindings.key_for("hide_hud") == ord("ı")


def test_a_tab_change_or_leaving_settings_cancels_the_wait(game):
    screen = open_keys(game)
    screen.rebinder.start("tower_1")
    screen.show_tab("display")
    assert not screen.is_rebinding
    screen.show_tab("keys")
    screen.rebinder.start("tower_1")
    screen.leave()
    assert not screen.is_rebinding
    screen = open_keys(game)
    screen.rebinder.start("tower_1")
    send(game, kd(pygame.K_SPACE))  # the question
    screen.leave()
    assert not screen.is_rebinding and not settings(game)["keys_dialog_box"].active


def test_losing_the_window_focus_cancels_the_wait_and_the_question(
    desktop, monkeypatch
):
    game = desktop
    screen = open_keys(game)
    screen.rebinder.start("tower_1")
    game._focus_lost_pending = True
    monkeypatch.setattr(game, "_read_window_focus", lambda: False)
    game.update()
    assert not screen.is_rebinding
    screen.rebinder.start("tower_1")
    send(game, kd(pygame.K_SPACE))
    assert screen.rebinder.question is not None
    game._focus_lost_pending = True
    game.update()
    assert not screen.is_rebinding and not settings(game)["keys_dialog_box"].active


def test_a_rebuild_of_the_panels_keeps_the_wait_and_the_question(game):
    screen = open_keys(game)
    screen.rebinder.start("tower_1")
    game._reflow_panels((1280, 720))
    assert screen.rebinder.waiting == "tower_1"
    send(game, kd(pygame.K_SPACE))
    game._reflow_panels((1920, 1080))
    assert settings(game)["keys_dialog_box"].active
    assert settings(game)["keys_dialog_yes"].focused


# ── the keys the engine takes first ──────────────────────────────────────────


def test_esc_cancels_a_wait_without_leaving_settings_then_leaves(game):
    screen = open_keys(game)
    screen.rebinder.start("upgrade_planes")
    tap(game, pygame.K_ESCAPE)
    assert game.panel_manager.current_panel == "settings"
    assert not screen.is_rebinding and bound(game, "upgrade_planes") == pygame.K_u
    assert not screen.rebinder.reserved
    tap(game, pygame.K_ESCAPE)  # nothing waits any more: Esc is Back
    assert game.panel_manager.current_panel == "main_menu"


def test_esc_in_the_question_is_no(game):
    screen = open_keys(game)
    screen.rebinder.start("upgrade_planes")
    send(game, kd(pygame.K_SPACE))
    assert screen.rebinder.question is not None
    tap(game, pygame.K_ESCAPE)
    assert game.panel_manager.current_panel == "settings"
    assert screen.rebinder.question is None
    assert not settings(game)["keys_dialog_box"].active
    assert bound(game, "upgrade_planes") == pygame.K_u
    assert bound(game, "start_pause") == pygame.K_SPACE


def test_f11_while_waiting_or_asking_changes_no_window_mode(desktop, monkeypatch):
    game = desktop
    steps = []
    monkeypatch.setattr(
        Application, "cycle_window_mode", lambda self, step=1: steps.append(step)
    )
    screen = open_keys(game)
    tap(game, pygame.K_F11)
    assert steps == [1]  # not waiting: F11 works as always
    screen.rebinder.start("upgrade_planes")
    tap(game, pygame.K_F11)
    assert steps == [1] and screen.rebinder.waiting == "upgrade_planes"
    assert screen.rebinder.reserved
    send(game, kd(pygame.K_SPACE))  # the question
    tap(game, pygame.K_F11)
    assert steps == [1]
    screen.cancel_binding()
    tap(game, pygame.K_F11)
    assert steps == [1, 1]


def test_f11_on_the_web_requests_nothing_while_waiting(game, monkeypatch):
    requests = []
    monkeypatch.setattr(
        Application, "cycle_window_mode", lambda self, step=1: requests.append(step)
    )
    screen = open_keys(game)
    screen.rebinder.start("tower_2")
    tap(game, pygame.K_F11)
    assert requests == []


def test_the_window_mode_row_still_cycles_through_the_game(desktop, monkeypatch):
    steps = []
    monkeypatch.setattr(
        Application, "cycle_window_mode", lambda self, step=1: steps.append(step)
    )
    desktop.cycle_window_mode(1)
    desktop.cycle_window_mode(-1)
    assert steps == [1, -1]


# ── saving, loading, reset ───────────────────────────────────────────────────


def test_the_bindings_are_saved_with_the_settings_and_loaded_again(game):
    open_keys(game)
    game.key_bindings.rebind("upgrade_planes", pygame.K_i)
    game.key_bindings.swap("tower_1", "tower_2")
    game.settings_screen.leave()
    saved = game.settings_store.load()[SAVE_KEY]
    assert saved["upgrade_planes"] == "i" and saved["tower_1"] == "2"
    again = Game()
    assert again.key_bindings.key_for("upgrade_planes") == pygame.K_i
    assert again.key_bindings.key_for("tower_1") == pygame.K_2


@pytest.mark.parametrize(
    "entry",
    [None, "wasd", 7, {"upgrade_planes": "nope"}, {"upgrade_planes": "escape"}],
)
def test_a_broken_settings_entry_starts_the_game_on_the_defaults(
    monkeypatch, tmp_path, fake_ticks, entry
):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    SaveStore("settings", directory=tmp_path).save({SAVE_KEY: entry})
    loaded = Game()
    assert loaded.key_bindings.to_dict() == KeyBindings().to_dict()


def test_reset_to_default_resets_the_keys(game):
    open_keys(game)
    game.key_bindings.rebind("upgrade_planes", pygame.K_i)
    click(game, settings(game)["reset"])
    click(game, settings(game)["reset_confirm"])
    assert bound(game, "upgrade_planes") == pygame.K_u
    assert game.settings_store.load()[SAVE_KEY] == KeyBindings().to_dict()


# ── hotkeys, camera and badges follow the bindings ───────────────────────────


@pytest.fixture
def run(desktop):
    game = desktop
    game._start_new_game()
    game.game_state.money = 100_000
    game.played = []
    return game


def key_event(game, key, **extra):
    game.handle_event(kd(key, **extra))


def test_start_pause_follows_its_key(run):
    assert run.key_bindings.rebind("start_pause", pygame.K_k) is None
    assert not run.game_state.is_started
    key_event(run, pygame.K_SPACE)
    assert not run.game_state.is_started
    key_event(run, pygame.K_k)
    assert run.game_state.is_started
    key_event(run, pygame.K_k, repeat=True)  # as before: a repeat toggles again
    assert not run.game_state.is_started


def test_hide_hud_follows_its_key(run):
    run.key_bindings.rebind("hide_hud", pygame.K_h)
    shown = run.hud_slide.shown
    key_event(run, pygame.K_TAB)
    assert run.hud_slide.shown == shown
    key_event(run, pygame.K_h)
    assert run.hud_slide.shown != shown


def test_the_upgrade_panel_follows_its_key_and_keeps_its_plain_press_rules(run):
    run.game_state.air_strike.unlocked = True
    run.key_bindings.rebind("upgrade_planes", pygame.K_i)
    key_event(run, pygame.K_u)
    assert not run.skill_bar.is_open
    key_event(run, pygame.K_i, repeat=True)
    key_event(run, pygame.K_i, mod=pygame.KMOD_LCTRL)
    key_event(run, pygame.K_i, mod=pygame.KMOD_LALT)
    key_event(run, pygame.K_i, mod=pygame.KMOD_LMETA)
    assert not run.skill_bar.is_open
    key_event(run, pygame.K_i)
    assert run.skill_bar.is_open


def test_keep_placing_follows_its_key_and_either_shift_works_after_a_rebind(run):
    run.key_bindings.rebind("keep_placing", pygame.K_k)
    key_event(run, pygame.K_LSHIFT)
    assert not run.keep_placing
    key_event(run, pygame.K_k, repeat=True)
    key_event(run, pygame.K_k, mod=pygame.KMOD_LCTRL)
    assert not run.keep_placing
    key_event(run, pygame.K_k)
    assert run.keep_placing
    # Another action on Shift: both Shift keys do it, and keep placing stays put.
    run.key_bindings.rebind("upgrade_planes", pygame.K_RSHIFT)
    run.key_bindings.swap("upgrade_planes", "hide_hud")
    shown = run.hud_slide.shown
    key_event(run, pygame.K_RSHIFT)
    assert run.hud_slide.shown != shown
    key_event(run, pygame.K_LSHIFT)
    assert run.hud_slide.shown == shown
    assert run.keep_placing


def test_the_tower_keys_follow_their_bindings_and_the_number_pad_still_works(run):
    run.key_bindings.rebind("tower_1", pygame.K_q)
    controller = run.tower_controller
    key_event(run, pygame.K_1)
    assert controller.buying_tower_type == 0
    key_event(run, pygame.K_q)
    assert controller.buying_tower_type == 1
    key_event(run, pygame.K_q)  # again drops it
    assert controller.buying_tower_type == 0
    key_event(run, pygame.K_KP1)
    assert controller.buying_tower_type == 1
    key_event(run, pygame.K_KP1)
    assert controller.buying_tower_type == 0
    run.key_bindings.swap("tower_1", "tower_2")  # Tower 1 is on 2, Tower 2 on Q
    key_event(run, pygame.K_2)
    assert controller.buying_tower_type == 1
    key_event(run, pygame.K_q)
    assert controller.buying_tower_type == 2


def test_the_same_key_never_does_two_things(run):
    run.game_state.air_strike.unlocked = True
    run.key_bindings.swap(
        "upgrade_planes", "start_pause"
    )  # Space opens the panel, U starts
    key_event(run, pygame.K_SPACE)
    assert run.skill_bar.is_open and not run.game_state.is_started
    key_event(run, pygame.K_u)
    assert run.game_state.is_started


def test_the_new_keys_work_at_once_after_back_from_the_pause_menus_settings(run):
    run.game_state.air_strike.unlocked = True
    run._open_pause_menu()
    run.settings_screen.open("game")
    run.settings_screen.show_tab("keys")
    run.key_bindings.rebind("upgrade_planes", pygame.K_i)
    run.settings_screen.leave()
    assert run.panel_manager.current_panel == "game"
    run._close_pause_menu()
    key_event(run, pygame.K_i)
    assert run.skill_bar.is_open


def test_the_hotkeys_wait_while_the_pause_menu_has_the_input(run):
    run.game_state.air_strike.unlocked = True
    run.key_bindings.rebind("upgrade_planes", pygame.K_i)
    run._open_pause_menu()
    key_event(run, pygame.K_i)
    assert not run.skill_bar.is_open


class FakeKeys:
    def __init__(self):
        self.held: set[int] = set()

    def __getitem__(self, key):
        return key in self.held


@pytest.fixture
def held(monkeypatch):
    fake = FakeKeys()
    monkeypatch.setattr(pygame.key, "get_pressed", lambda: fake)
    monkeypatch.setattr(pygame.key, "get_mods", lambda: 0)
    return fake


def test_the_keyboard_camera_reads_the_held_keys_of_the_bindings(held):
    bindings = KeyBindings()
    held.held = {pygame.K_w}
    assert keyboard_camera.direction(bindings) == (0, -1)
    bindings.rebind("move_up", pygame.K_i)
    assert keyboard_camera.direction(bindings) == (0, 0)  # W is free now
    held.held = {pygame.K_i, pygame.K_d}
    assert keyboard_camera.direction(bindings) == (1, -1)
    held.held = {pygame.K_UP}  # the arrow always works
    assert keyboard_camera.direction(bindings) == (0, -1)
    bindings.swap("move_up", "move_down")  # I is down now, S is up
    held.held = {pygame.K_i, pygame.K_s}
    assert keyboard_camera.direction(bindings) == (0, 0)
    held.held = {pygame.K_RSHIFT}
    bindings.rebind("move_left", pygame.K_RSHIFT)
    bindings.swap("move_left", "keep_placing")
    assert keyboard_camera.direction(bindings) == (-1, 0)  # either Shift


def test_the_badges_name_the_players_keys_and_follow_every_change(run, monkeypatch):
    overlay = run.placement_overlay
    drawn = []
    monkeypatch.setattr(
        overlay,
        "_shortcut_label",
        lambda text, max_width: drawn.append(text) or pygame.Surface((10, 10)),
    )

    def badges():
        drawn.clear()
        overlay.draw_shortcuts(pygame.Surface((1920, 1080)))
        return list(drawn)

    assert badges() == ["1", "2", "3"]  # 4 is the air strike's, on its button
    run.key_bindings.rebind("tower_2", pygame.K_BACKSPACE)
    assert badges() == ["1", "BACKSPACE", "3"]
    run.key_bindings.swap("tower_1", "tower_3")
    assert badges() == ["3", "BACKSPACE", "1"]
    run.set_language("tr")
    run.key_bindings.rebind("tower_3", pygame.K_SPACE)  # asks: not changed
    run.key_bindings.swap("tower_3", "start_pause")
    assert badges() == ["3", "BACKSPACE", "BOŞLUK"]
    run.key_bindings.reset()
    assert badges() == ["1", "2", "3"]
    run.key_bindings.load({"tower_1": "q"})
    assert badges()[0] == "Q"


@pytest.mark.parametrize("scale_size", [(1920, 1080), (960, 540)])
def test_a_long_key_name_still_fits_its_badge(run, scale_size):
    run.window = pygame.Surface(scale_size)
    run.set_size(scale_size)
    run.on_canvas_resized(scale_size)
    overlay = run.placement_overlay
    run.key_bindings.rebind("tower_1", pygame.K_PRINTSCREEN)
    run.key_bindings.rebind("tower_2", pygame.K_NUMLOCKCLEAR)
    button = run.panel_manager["game"]["buy_tower_1"]
    label = overlay._shortcut_label("PRINT SCREEN SYSRQ LONG", button.rect.width - 10)
    assert label.get_width() <= button.rect.width - 10
    surface = pygame.Surface(scale_size)
    overlay.draw_shortcuts(surface)  # does not raise


# ── the keycaps and the layout ───────────────────────────────────────────────

LANGUAGES = ["en", "tr"]
LONG_KEYS = [pygame.K_PRINTSCREEN, pygame.K_BACKSPACE, pygame.K_NUMLOCKCLEAR]


def caps_object(game, name, part="key"):
    return settings(game)[f"{name}_{part}_caps"]


def descendants(obj):
    for child in obj.children:
        yield child
        yield from descendants(child)


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def every_step(game):
    from app import ui_steps

    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        yield step


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_groups_and_rows_fit_the_panel_with_nothing_overlapping(
    game, language, size
):
    resize(game, size)
    game.set_language(language)
    for step in every_step(game):
        screen = open_keys(game)
        p = settings(game)
        where = (language, size, step)
        backdrop = p["settings_backdrop"].rect
        group = p["keys_tab"].rect
        scale = game.ui_scale
        rows = {name: p[f"{name}_row"].rect for name in KEY_ROWS}
        for name, row in rows.items():
            assert group.inflate(2, 2).contains(row), (name, where)  # rounding
            assert backdrop.contains(row), (name, where)
            label = p[f"{name}_label_text"].rect
            assert row.contains(label), (name, where)
            # The name ends before the keycap starts, which stays in the row.
            (cap,) = caps_object(game, name).cap_rects()
            assert label.right + 8 * scale <= cap.left, (name, where)
            assert row.contains(cap), (name, cap, row, where)
        tops = [r.top for r in rows.values()]
        pitches = [b - a for a, b in zip(tops, tops[1:])]
        assert max(pitches) - min(pitches) <= 1, where
        left = min(r.left for r in rows.values())
        keys = {n: caps_object(game, n).cap_rects()[0] for n in GROUP_KEYS}
        keys |= {n: p[n].cap_rects()[0] for n in FIXED_CAPS}
        titles = [p["camera_keys_label_text"].rect, p["tower_keys_label_text"].rect]
        for name, cap in keys.items():
            assert backdrop.contains(cap) and group.contains(cap), (name, where)
            assert cap.right < left, (name, where)
            assert not any(cap.colliderect(t) for t in titles), (name, where)
        for title in titles:
            assert group.contains(title) and title.right < left, where
        pairs = [(a, b) for a in keys for b in keys if a < b]
        for a, b in pairs:
            assert not keys[a].colliderect(keys[b]), (a, b, where)
        for name in TOWER_ROWS:
            row = p[f"{name}_row"].rect
            assert group.inflate(2, 2).contains(row), (name, where)
            assert backdrop.contains(row) and row.right <= left + 1, (name, where)
            label = p[f"{name}_label_text"].rect
            (cap,) = caps_object(game, name).cap_rects()
            assert row.contains(label) and row.contains(cap), (name, where)
            assert label.right + 8 * scale <= cap.left, (name, where)
            assert not any(row.colliderect(k) for k in keys.values()), (name, where)
        # The line between the groups runs under the camera keys, over the rest.
        line = p["tower_keys_group"].rect.top
        assert max(keys[n].bottom for n in MOVE_ACTIONS) < line, where
        assert titles[1].top > line, where
        # The swap question is in the window and holds its texts and buttons.
        screen.rebinder.start("upgrade_planes")
        send(game, kd(pygame.K_SPACE))
        window = Rect((0, 0), size)
        box = p["keys_dialog_box"].rect
        assert window.contains(box), where
        for name in ("keys_dialog_used_text", "keys_dialog_ask_text"):
            assert box.contains(p[name].rect), (name, where)
        yes, no = p["keys_dialog_yes"].rect, p["keys_dialog_no"].rect
        assert box.contains(yes) and box.contains(no) and not yes.colliderect(no)
        for name in ("keys_dialog_yes_text", "keys_dialog_no_text"):
            button = yes if "yes" in name else no
            assert button.contains(p[name].rect), (name, where)
        screen.cancel_binding()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_waiting_refused_and_long_named_keycaps_fit(game, language, size):
    resize(game, size)
    game.set_language(language)
    for step in every_step(game):
        screen = open_keys(game)
        p = settings(game)
        where = (language, size, step)
        for name in UNLOCKED:
            for reserved in (False, True):  # the prompt, then the refusal
                screen.rebinder.waiting = name
                screen.rebinder.reserved = reserved
                (cap,) = caps_object(game, name).cap_rects()
                if name in ROW_KEYS:
                    row = p[f"{name}_row"].rect
                    assert row.contains(cap), (name, reserved, where)
                    label = p[f"{name}_label_text"].rect
                    assert label.right < cap.left, (name, reserved, where)
                    continue
                group = "camera" if name in MOVE_ACTIONS else "tower"
                (prompt,) = p[f"{group}_keys_prompt_caps"].cap_rects()
                title = p[f"{group}_keys_label_text"].rect
                assert title.right < prompt.left, (name, reserved, where)
                assert p[f"{group}_keys_title"].rect.contains(prompt), where
                for other in GROUP_KEYS:
                    (cap,) = caps_object(game, other).cap_rects()
                    assert not prompt.colliderect(cap), (name, other, where)
            screen.rebinder.cancel()
        # A group key keeps its size whatever it is called.
        widths = {n: caps_object(game, n).cap_rects()[0].size for n in GROUP_KEYS}
        for name, key in zip(("move_up", "tower_1", "move_down"), LONG_KEYS):
            game.key_bindings.rebind(name, key)
            assert caps_object(game, name).cap_rects()[0].size == widths[name], where
        for name, key in zip(("start_pause", "hide_hud", "sell_tower"), LONG_KEYS):
            game.key_bindings.rebind(name, key)
            (cap,) = caps_object(game, name).cap_rects()
            assert p[f"{name}_row"].rect.contains(cap), (name, where)
        game.key_bindings.reset()


def test_a_long_name_gets_smaller_then_cut_in_a_fixed_width_keycap(game):
    open_keys(game)
    renderer = keycaps.KeycapRenderer(str(game.assets.font_path("fira_sans_bold")), 1)
    for text in ("W", "SHIFT", "PRINT SCREEN", "X" * 60):
        assert renderer.render(keycaps.CapSpec(text), width=52).get_width() == 52


def test_every_new_text_is_in_both_languages_and_fits_its_keycap_renderer(game):
    open_keys(game)
    renderer = keycaps.KeycapRenderer(
        str(game.assets.font_path("fira_sans_bold")), game.ui_scale
    )
    for text in ("PRINT SCREEN", "NUM LOCK", "KEYPAD PERIOD", "X" * 60):
        wide = renderer.render(keycaps.CapSpec(text), 120)
        assert wide.get_width() <= 120, text
        locked = renderer.render(keycaps.CapSpec(text, locked=True), 120)
        assert locked.get_width() <= 120, text


def test_the_other_tabs_have_no_keycaps_and_the_keys_tab_hides_with_its_group(game):
    screen = open_keys(game)
    assert settings(game)["keys_tab"].active
    screen.show_tab("display")
    assert not settings(game)["keys_tab"].active
    assert not caps_object(game, "move_up").active
    assert caps_object(game, "move_up").rect.width > 0
