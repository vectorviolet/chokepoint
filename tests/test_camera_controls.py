"""The camera controls (#119): Settings > CONTROLS (Edge scroll, Scroll speed,
Right-drag pan, Drag speed), the keyboard camera (W/A/S/D and the arrows) and
a right-drag that is not a right-click, on a real Game (saves in a temporary
folder). The CONTROLS tab's layout is in `test_settings_layout.py`, the
checkbox rows' clicks in `test_settings_checkboxes.py`."""

import math
from functools import partial

import pygame
import pytest
from pygame import Rect
from pygame.math import Vector2

import app.game
from app import keyboard_camera
from app.camera_settings import (
    DRAG_SPEED,
    MAX_PERCENT,
    MIN_PERCENT,
    SCROLL_SPEED,
    SPEED_SETTINGS,
    STEP,
    clamp_percent,
    percent_from_slider,
    saved_speed,
    slider_from_percent,
)
from app.key_bindings import KeyBindings
from app.game import Game
from app.game_events import RIGHT_CLICK_MAX_MS, RIGHT_CLICK_MAX_PX
from app.settings_tabs import CHECKED, SETTINGS_TABS, TOGGLE_SETTINGS
from gameplay.towers import TowerFactory
from pygamine import Camera, SaveStore
from util.constants import TICK_MS

W, A, S, D = pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d
UP, DOWN, LEFT, RIGHT = pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT
MIDDLE = (960, 540)  # no edge scroll
FRAME_MS = 10 * TICK_MS  # a frame of 10 ticks: 100 px at speed 10 and 100%
STEP_PX = 10 * 10  # camera.speed (10 px per tick) over those 10 ticks


class FakeKeys:
    """What `pygame.key.get_pressed()` and `get_mods()` report."""

    def __init__(self) -> None:
        self.held: set[int] = set()
        self.mods = 0

    def __getitem__(self, key: int) -> bool:
        return key in self.held


@pytest.fixture
def keys(monkeypatch):
    fake = FakeKeys()
    monkeypatch.setattr(pygame.key, "get_pressed", lambda: fake)
    monkeypatch.setattr(pygame.key, "get_mods", lambda: fake.mods)
    return fake


@pytest.fixture
def focus(monkeypatch):
    state = {"focused": True}
    monkeypatch.setattr(pygame.key, "get_focused", lambda: state["focused"])
    return state


@pytest.fixture
def mouse(monkeypatch):
    state = {"pos": MIDDLE}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: state["pos"])
    return state


@pytest.fixture
def make_game(monkeypatch, tmp_path, keys, focus, mouse, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))

    def make() -> Game:
        g = Game()
        g._start_new_game()
        g.camera.center_on((1500, 1000))  # far from every map edge
        g.mouse.position = MIDDLE
        fake_ticks["t"] += 1000
        g.update()  # the first frame measures no time
        return g

    return make


@pytest.fixture
def game(make_game):
    return make_game()


def frame(game, fake_ticks, ms=FRAME_MS) -> None:
    fake_ticks["t"] += ms
    game.update()


def offset(game) -> Vector2:
    """Where the map's top-left corner is on the screen."""
    return game.camera.world_to_screen((0, 0))


def scrolled(game, fake_ticks, ms=FRAME_MS) -> Vector2:
    """How far one frame moves the map, in screen px (+x: the map moved right)."""
    before = offset(game)
    frame(game, fake_ticks, ms)
    return offset(game) - before


def right_edge(game) -> tuple[int, int]:
    area = game.camera.scroll_rect
    return area.right - 5, area.centery


def bottom_right(game) -> tuple[int, int]:
    area = game.camera.scroll_rect
    return area.right - 5, area.bottom - 5


def close(actual, expected, abs=1e-6):
    """Two points or sizes equal to within `abs` (pytest.approx can't compare
    two Vector2)."""
    return tuple(actual) == pytest.approx(tuple(expected), abs=abs)


def move_mouse(game, mouse, pos) -> None:
    mouse["pos"] = pos
    game.mouse.update()


def send(game, kind, **fields) -> None:
    pos = fields.setdefault("pos", game.mouse.position)
    game.mouse.position = pos
    game.handle_event(pygame.event.Event(kind, **fields))


def raw(game, kind, **fields) -> None:
    """An event as the real loop delivers it: `mouse.position` was read at the
    start of the frame and is not updated by the events that come after."""
    game.handle_event(pygame.event.Event(kind, **fields))


def right_press(game, pos) -> None:
    raw(game, pygame.MOUSEBUTTONDOWN, button=3, pos=pos)


def right_release(game, pos) -> None:
    raw(game, pygame.MOUSEBUTTONUP, button=3, pos=pos)


def right_move(game, pos) -> None:
    raw(game, pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 1))


def right_drag(game, start, end) -> None:
    right_press(game, start)
    right_move(game, end)


def hold(fake_ticks, ms=RIGHT_CLICK_MAX_MS + 1) -> None:
    """The button stays down `ms` more; by default too long for a click."""
    fake_ticks["t"] += ms


def a_tower(game):
    tower = TowerFactory.create(
        2, 10, 10, game.tower_config, game.assets, None, map_width=3008
    )
    tower.now = game.game_state.time_ms
    game.towers.append(tower)
    return tower


# ── the speed rows' numbers ──────────────────────────────────────────────────


def test_a_speed_runs_from_25_to_200_percent_in_steps_of_5():
    values = [percent_from_slider(i / 1000) for i in range(1001)]
    assert min(values) == MIN_PERCENT == 25
    assert max(values) == MAX_PERCENT == 200
    assert sorted(set(values)) == list(range(25, 201, 5))
    assert percent_from_slider(-3) == 25 and percent_from_slider(7) == 200


def test_the_slider_position_of_a_percent_maps_back_to_it():
    for percent in range(25, 201, 5):
        position = slider_from_percent(percent)
        assert 0.0 <= position <= 1.0
        assert percent_from_slider(position) == percent
    assert slider_from_percent(25) == 0.0 and slider_from_percent(200) == 1.0


@pytest.mark.parametrize(
    "value, expected",
    [
        (100, 100),
        (100.0, 100),
        (87, 85),  # the nearest step
        (88, 90),
        (0, 25),
        (-50, 25),
        (24.9, 25),
        (1000, 200),
        (1e308, 200),
    ],
)
def test_a_saved_speed_is_clamped_and_rounded_to_a_step(value, expected):
    assert saved_speed({"scroll_speed": value}, "scroll_speed", 100) == expected


@pytest.mark.parametrize(
    "value",
    [
        10**400,  # too big for a float
        None,
        "150",
        [150],
        {"a": 1},
        True,
        False,
        float("nan"),
        float("inf"),
        -math.inf,
    ],
)
def test_a_saved_speed_that_is_no_number_loads_the_default(value):
    assert saved_speed({"scroll_speed": value}, "scroll_speed", 60) == 60
    assert saved_speed({}, "scroll_speed", 60) == 60


def test_the_shipped_speeds_are_valid_steps_at_100_percent(game):
    for speed in SPEED_SETTINGS:
        assert game._default_camera_speeds[speed.key] == 100
        assert (
            clamp_percent(game.camera_speeds[speed.key])
            == game.camera_speeds[speed.key]
        )


# ── the CONTROLS tab: the checkboxes and the sliders ─────────────────────────


def settings(game):
    return game.panel_manager["settings"]


def open_controls(game) -> None:
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab("controls")


def drag_slider(game, speed, ratio) -> float:
    slider = settings(game)[speed.slider]
    # A whole pixel on the slider (its right edge is outside it); returns the
    # slider position that pixel stands for.
    x = min(slider.rect.left + round(ratio * slider.rect.width), slider.rect.right - 1)
    y = slider.rect.centery
    send(game, pygame.MOUSEBUTTONDOWN, button=1, pos=(x, y))
    send(game, pygame.MOUSEBUTTONUP, button=1, pos=(x, y))
    return (x - slider.rect.left) / slider.rect.width


def test_the_controls_tab_is_shown_with_its_four_rows_in_order(game):
    tab = next(t for t in SETTINGS_TABS if t.key == "controls")
    assert tab.shown
    assert tab.row_names == ("edge_scroll", "scroll_speed", "drag_pan", "drag_speed")
    assert [row.name for row in tab.rows] == ["edge_scroll", "drag_pan"]
    open_controls(game)
    assert settings(game)["controls_tab"].active
    assert settings(game)["tab_controls_button"].active
    ys = [settings(game)[f"{n}_row"].rect.top for n in tab.row_names]
    assert ys == sorted(ys) and len(set(ys)) == 4


def test_the_defaults_are_both_checkboxes_on_and_both_speeds_100(game):
    assert game.toggles["edge_scroll"] and game.toggles["drag_pan"]
    assert game.camera_speeds == {"scroll_speed": 100, "drag_speed": 100}
    camera = game.camera
    assert camera.edge_scroll_enabled and camera.drag_pan_enabled
    assert camera.speed == 10  # config/settings.yaml's camera.speed: today's
    assert camera.drag_pan_sensitivity == 1.0
    open_controls(game)
    for key in ("edge_scroll", "drag_pan"):
        assert settings(game)[f"{key}_check_button"].state == CHECKED
        assert key in TOGGLE_SETTINGS
    for speed in SPEED_SETTINGS:
        assert settings(game)[speed.label].text == "100%"
        assert settings(game)[speed.slider].value == slider_from_percent(100)


@pytest.mark.parametrize(
    "key, attribute",
    [
        ("edge_scroll", "edge_scroll_enabled"),
        ("drag_pan", "drag_pan_enabled"),
    ],
)
def test_a_checkbox_is_applied_to_the_camera_at_once_and_saved(
    game, make_game, key, attribute
):
    open_controls(game)
    box = settings(game)[f"{key}_check_button"]
    for on in (False, True, False):
        send(game, pygame.MOUSEBUTTONDOWN, button=1, pos=box.rect.center)
        send(game, pygame.MOUSEBUTTONUP, button=1, pos=box.rect.center)
        assert getattr(game.camera, attribute) is on
    assert getattr(game.camera, attribute) is False
    game.settings_screen.leave()
    assert game.settings_store.load()[key] is False
    assert getattr(make_game().camera, attribute) is False


def test_the_slider_head_snaps_to_the_stored_step(game):
    open_controls(game)
    for speed in SPEED_SETTINGS:
        slider = settings(game)[speed.slider]
        for ratio in (0.0, 0.5, 0.123, 0.987, 1.0):
            position = drag_slider(game, speed, ratio)
            percent = game.camera_speeds[speed.key]
            assert percent == percent_from_slider(position)
            assert (percent - MIN_PERCENT) % STEP == 0
            assert slider.value == slider_from_percent(percent)  # the drawn head
            assert settings(game)[speed.label].text == f"{percent}%"


def test_a_dragged_slider_ends_on_a_step_not_between(game):
    open_controls(game)
    slider = settings(game)[SCROLL_SPEED.slider]
    rect = slider.rect
    send(game, pygame.MOUSEBUTTONDOWN, button=1, pos=(rect.left + 3, rect.centery))
    for x in range(rect.left, rect.right, 7):
        send(
            game,
            pygame.MOUSEMOTION,
            pos=(x, rect.centery),
            rel=(7, 0),
            buttons=(1, 0, 0),
        )
        assert slider.value == slider_from_percent(game.camera_speeds["scroll_speed"])
    send(game, pygame.MOUSEBUTTONUP, button=1, pos=(rect.right, rect.centery))


def test_the_scroll_speed_is_a_share_of_the_camera_speed(game):
    open_controls(game)
    drag_slider(game, SCROLL_SPEED, 1.0)
    assert game.camera.speed == pytest.approx(20)
    drag_slider(game, SCROLL_SPEED, 0.0)
    assert game.camera.speed == pytest.approx(2.5)
    assert game.camera.drag_pan_sensitivity == 1.0  # the other speed is its own


def test_the_drag_speed_is_the_drag_pan_factor(game):
    open_controls(game)
    drag_slider(game, DRAG_SPEED, 1.0)
    assert game.camera.drag_pan_sensitivity == pytest.approx(2.0)
    drag_slider(game, DRAG_SPEED, 0.0)
    assert game.camera.drag_pan_sensitivity == pytest.approx(0.25)
    assert game.camera.speed == 10


def test_the_speeds_are_saved_and_restored(game, make_game):
    game.set_camera_speed("scroll_speed", 150)
    game.set_camera_speed("drag_speed", 40)
    game.save_settings()
    saved = game.settings_store.load()
    assert (saved["scroll_speed"], saved["drag_speed"]) == (150, 40)
    restarted = make_game()
    assert restarted.camera_speeds == {"scroll_speed": 150, "drag_speed": 40}
    assert restarted.camera.speed == 15
    assert restarted.camera.drag_pan_sensitivity == 0.4
    open_controls(restarted)
    assert settings(restarted)["scroll_speed_value_text"].text == "150%"
    assert settings(restarted)["scroll_speed_slider"].value == slider_from_percent(150)


@pytest.mark.parametrize(
    "saved, expected",
    [
        ({}, (100, 100)),  # an old settings file
        ({"scroll_speed": None, "drag_speed": "fast"}, (100, 100)),
        ({"scroll_speed": True, "drag_speed": [1]}, (100, 100)),
        ({"scroll_speed": float("nan"), "drag_speed": float("inf")}, (100, 100)),
        ({"scroll_speed": 7, "drag_speed": 9999}, (25, 200)),
        ({"scroll_speed": 87, "drag_speed": 62.4}, (85, 60)),
    ],
)
def test_missing_or_bad_saved_speeds_load_a_valid_value(
    game, make_game, saved, expected
):
    game.settings_store.save(saved)
    restarted = make_game()
    assert tuple(restarted.camera_speeds.values()) == expected
    assert restarted.camera.speed == 10 * expected[0] / 100


def test_bad_saved_checkbox_values_never_break_the_camera(game, make_game):
    game.settings_store.save({"edge_scroll": None, "drag_pan": "yes"})
    restarted = make_game()
    assert restarted.camera.edge_scroll_enabled in (True, False)
    assert restarted.camera.drag_pan_enabled in (True, False)


def test_a_speed_outside_the_range_or_a_step_is_refused_and_changes_nothing(game):
    for percent in (24, 205, 87, 0, -5, 100.5):
        with pytest.raises(ValueError):
            game.set_camera_speed("scroll_speed", percent)
    with pytest.raises(ValueError):
        game.set_camera_speed("zoom_speed", 100)
    assert game.camera_speeds == {"scroll_speed": 100, "drag_speed": 100}
    assert game.camera.speed == 10


def test_reset_restores_both_checkboxes_and_both_speeds_and_saves(game):
    open_controls(game)
    game.set_toggle("edge_scroll", False)
    game.set_toggle("drag_pan", False)
    game.set_camera_speed("scroll_speed", 200)
    game.set_camera_speed("drag_speed", 25)
    game.settings_screen.bind()

    game.reset_settings()

    camera = game.camera
    assert camera.edge_scroll_enabled and camera.drag_pan_enabled
    assert camera.speed == 10 and camera.drag_pan_sensitivity == 1.0
    assert game.camera_speeds == {"scroll_speed": 100, "drag_speed": 100}
    for speed in SPEED_SETTINGS:
        assert settings(game)[speed.slider].value == slider_from_percent(100)
        assert settings(game)[speed.label].text == "100%"
    for key in ("edge_scroll", "drag_pan"):
        assert settings(game)[f"{key}_check_button"].state == CHECKED
    saved = game.settings_store.load()
    assert saved["scroll_speed"] == saved["drag_speed"] == 100
    assert saved["edge_scroll"] is saved["drag_pan"] is True


def test_the_speeds_work_with_their_checkbox_off(game, fake_ticks):
    game.set_toggle("edge_scroll", False)
    game.set_camera_speed("scroll_speed", 200)
    assert game.camera.speed == 20  # the keyboard still uses it
    game.set_toggle("drag_pan", False)
    game.set_camera_speed("drag_speed", 50)
    assert game.camera.drag_pan_sensitivity == 0.5
    game.set_toggle("drag_pan", True)  # back on: the speed was kept
    assert game.camera.drag_pan_sensitivity == 0.5


def test_the_menu_demos_camera_ignores_these_settings(game):
    demo = game.menu_demo.camera
    assert demo is not game.camera
    before = (demo.speed, demo.edge_scroll_enabled, demo.drag_pan_enabled)
    game.set_toggle("edge_scroll", False)
    game.set_toggle("drag_pan", True)
    game.set_camera_speed("scroll_speed", 200)
    game.set_camera_speed("drag_speed", 50)
    assert (demo.speed, demo.edge_scroll_enabled, demo.drag_pan_enabled) == before
    assert demo.drag_pan_sensitivity == 1.0


# ── edge scroll and right-drag pan, live ─────────────────────────────────────


def test_edge_scroll_follows_its_checkbox_and_speed(game, mouse, fake_ticks):
    move_mouse(game, mouse, right_edge(game))  # the right edge
    assert close(scrolled(game, fake_ticks), Vector2(-STEP_PX, 0))  # today's speed
    game.set_camera_speed("scroll_speed", 50)
    assert close(scrolled(game, fake_ticks), Vector2(-STEP_PX / 2, 0))
    game.set_toggle("edge_scroll", False)
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    game.set_toggle("edge_scroll", True)
    assert scrolled(game, fake_ticks).x < 0


@pytest.mark.parametrize("percent, factor", [(100, 1.0), (50, 0.5), (200, 2.0)])
def test_the_drag_follows_the_mouse_by_the_drag_speed(game, percent, factor):
    game.set_camera_speed("drag_speed", percent)
    before = offset(game)
    right_drag(game, (900, 500), (800, 450))
    assert close(offset(game) - before, Vector2(-100, -50) * factor)


def test_a_right_drag_pans_only_with_the_checkbox_on(game):
    game.set_toggle("drag_pan", False)
    before = offset(game)
    right_drag(game, (900, 500), (800, 450))
    right_release(game, (800, 450))
    assert offset(game) == before
    game.set_toggle("drag_pan", True)
    right_drag(game, (900, 500), (800, 450))
    assert offset(game) != before


# ── right-click versus right-drag ────────────────────────────────────────────


def test_a_right_drag_while_placing_keeps_the_placement(game, fake_ticks):
    game.tower_controller.buying_tower_type = 2
    right_drag(game, (900, 500), (800, 450))
    hold(fake_ticks)
    right_release(game, (800, 450))
    assert game.tower_controller.buying_tower_type == 2
    assert game.camera.last_right_release_was_drag


def test_a_plain_right_click_while_placing_still_cancels(game):
    game.tower_controller.buying_tower_type = 2
    right_press(game, (900, 500))
    right_release(game, (900, 500))
    assert game.tower_controller.buying_tower_type == 0


def test_a_right_drag_with_a_tower_selected_keeps_the_selection(game, fake_ticks):
    tower = a_tower(game)
    game.game_state.selected_tower = tower
    right_drag(game, (900, 500), (800, 450))
    hold(fake_ticks)
    right_release(game, (800, 450))
    assert game.game_state.selected_tower is tower
    right_press(game, (900, 500))
    right_release(game, (900, 500))
    assert game.game_state.selected_tower is None


def test_a_right_click_cancels_with_drag_pan_off_too(game):
    game.set_toggle("drag_pan", False)
    tower = a_tower(game)
    game.game_state.selected_tower = tower
    right_drag(game, (900, 500), (800, 450))
    right_release(game, (800, 450))  # nothing was dragged: it is a right-click
    assert game.game_state.selected_tower is None


def test_a_right_click_after_a_drag_is_a_click_again(game, fake_ticks):
    game.tower_controller.buying_tower_type = 2
    right_drag(game, (900, 500), (800, 450))
    hold(fake_ticks)
    right_release(game, (800, 450))
    assert game.tower_controller.buying_tower_type == 2
    right_press(game, (800, 450))
    right_release(game, (800, 450))
    assert game.tower_controller.buying_tower_type == 0


def test_a_drag_cut_short_by_a_popup_never_swallows_a_later_right_click(
    game, fake_ticks
):
    right_drag(game, (900, 500), (800, 450))
    assert game.camera.is_dragging
    game._open_pause_menu()
    frame(game, fake_ticks)
    assert not game.camera.is_dragging  # nothing stuck
    right_release(game, (800, 450))  # the pause menu's, never the camera's
    game._close_pause_menu()
    game.tower_controller.buying_tower_type = 2
    right_press(game, (700, 400))
    right_release(game, (700, 400))
    assert game.tower_controller.buying_tower_type == 0


def test_the_stale_flag_of_an_earlier_drag_does_not_cancel_the_next_release_wrongly(
    game,
):
    """The flag is read on the release the camera has just seen, not left over."""
    right_drag(game, (900, 500), (800, 450))
    right_release(game, (800, 450))
    assert game.camera.last_right_release_was_drag
    game.tower_controller.buying_tower_type = 2
    send(game, pygame.MOUSEBUTTONUP, button=1, pos=(5, 5))  # not a right release
    right_press(game, (900, 500))
    right_release(game, (900, 500))
    assert game.tower_controller.buying_tower_type == 0


@pytest.mark.parametrize("how", ["popup", "page", "focus"])
def test_edge_scroll_works_again_after_a_drag_was_cut_short(
    game, mouse, fake_ticks, focus, how
):
    right_drag(game, (900, 500), (800, 450))
    if how == "popup":
        game._open_pause_menu()
    elif how == "page":
        game.panel_manager.current_panel = "main_menu"
    else:
        focus["focused"] = False
    frame(game, fake_ticks)
    assert not game.camera.is_dragging
    game.panel_manager.current_panel = "game"
    game._close_pause_menu()
    focus["focused"] = True
    move_mouse(game, mouse, right_edge(game))
    frame(game, fake_ticks)
    assert scrolled(game, fake_ticks).x < 0


# ── a quick right press that stays near its start is a click (#293) ──────────


def start_placing(game) -> None:
    game.tower_controller.buying_tower_type = 2


def select_a_tower(game) -> None:
    game.game_state.selected_tower = a_tower(game)


def aim_the_strike(game) -> None:
    game.game_state.air_strike.unlocked = True
    game._use_strike()


# What a right click cancels: how it starts, and whether it is still on.
CANCELABLE = {
    "placement": (start_placing, lambda g: g.tower_controller.is_construct_mode()),
    "selection": (select_a_tower, lambda g: g.game_state.selected_tower is not None),
    "aim": (aim_the_strike, lambda g: g.aiming),
}


@pytest.fixture(params=CANCELABLE)
def is_on(request, game):
    start, check = CANCELABLE[request.param]
    start(game)
    assert check(game)
    return lambda: check(game)


@pytest.mark.parametrize("held_ms", [0, RIGHT_CLICK_MAX_MS])
def test_a_quick_right_click_cancels_while_the_mouse_moves(
    game, fake_ticks, is_on, held_ms
):
    before = offset(game)
    right_drag(game, (900, 500), (880, 490))
    assert game.camera.is_dragging
    hold(fake_ticks, held_ms)
    right_move(game, (850, 470))
    right_release(game, (850, 470))
    assert not is_on()
    assert close(offset(game), before)  # the map is back where it was


def test_a_fast_far_drag_pans_and_cancels_nothing(game, is_on):
    before = offset(game)
    right_drag(game, (900, 500), (800, 450))
    right_release(game, (800, 450))  # no time has passed
    assert is_on()
    assert close(offset(game) - before, (-100, -50))


@pytest.mark.parametrize("past_px, cancels", [(0, True), (1, False)])
def test_the_distance_limit_of_a_quick_click(game, is_on, past_px, cancels):
    distance = RIGHT_CLICK_MAX_PX + past_px
    before = offset(game)
    right_drag(game, (900, 500), (900 - distance, 500))
    right_release(game, (900 - distance, 500))
    assert is_on() != cancels
    assert close(offset(game) - before, (0 if cancels else -distance, 0))


def test_a_quick_drag_out_and_back_is_still_a_drag(game, is_on):
    """The farthest point counts, not where the button is released."""
    before = offset(game)
    right_drag(game, (900, 500), (900 - RIGHT_CLICK_MAX_PX - 1, 500))
    right_move(game, (890, 500))
    right_release(game, (890, 500))
    assert is_on()
    assert close(offset(game) - before, (-10, 0))


def test_a_far_drag_does_not_spoil_the_next_quick_click(game, is_on):
    right_drag(game, (900, 500), (700, 500))
    right_release(game, (700, 500))
    assert is_on()
    right_drag(game, (700, 500), (680, 500))
    right_release(game, (680, 500))
    assert not is_on()


def test_the_distance_is_measured_on_the_canvas(game):
    """In a window half the canvas size, half as many window pixels reach it."""
    game.mouse.scale = (2.0, 2.0)
    start_placing(game)
    past = RIGHT_CLICK_MAX_PX // 2 + 1
    right_drag(game, (450, 250), (450 - past, 250))
    right_release(game, (450 - past, 250))
    assert game.tower_controller.is_construct_mode()


def test_a_slow_short_drag_cancels_nothing(game, fake_ticks, is_on):
    before = offset(game)
    right_drag(game, (900, 500), (880, 490))
    hold(fake_ticks)
    right_release(game, (880, 490))
    assert is_on()
    assert close(offset(game) - before, (-20, -10))


def test_a_long_right_drag_pans_and_cancels_nothing(game, fake_ticks, is_on):
    before = offset(game)
    right_drag(game, (900, 500), (800, 450))
    hold(fake_ticks)
    right_release(game, (800, 450))
    assert is_on()
    assert close(offset(game) - before, (-100, -50))


@pytest.mark.parametrize("held_ms", [0, RIGHT_CLICK_MAX_MS + 1])
def test_any_right_press_cancels_with_drag_pan_off(game, fake_ticks, is_on, held_ms):
    game.set_toggle("drag_pan", False)
    before = offset(game)
    right_drag(game, (900, 500), (800, 450))
    hold(fake_ticks, held_ms)
    right_release(game, (800, 450))
    assert not is_on()
    assert close(offset(game), before)


@pytest.mark.parametrize("how", ["popup", "page", "focus"])
def test_a_quick_drag_cut_off_is_no_click(game, fake_ticks, focus, is_on, how):
    """The whole press is shorter than a click, but something came between."""
    right_drag(game, (900, 500), (880, 490))
    if how == "popup":
        game._open_pause_menu()
    elif how == "page":
        game.panel_manager.current_panel = "main_menu"
    else:
        focus["focused"] = False
    frame(game, fake_ticks, 10)
    game.panel_manager.current_panel = "game"
    game._close_pause_menu()
    focus["focused"] = True
    frame(game, fake_ticks, 10)
    before, was_on = offset(game), is_on()
    right_release(game, (880, 490))
    assert is_on() == was_on
    assert close(offset(game), before)


def test_the_click_time_is_real_time_not_game_time(game, fake_ticks):
    start_placing(game)
    right_drag(game, (900, 500), (880, 490))
    game.game_state.time_ms += 10 * RIGHT_CLICK_MAX_MS  # x4 speed, say
    right_release(game, (880, 490))
    assert not game.tower_controller.is_construct_mode()


def test_a_quick_click_keeps_what_the_keyboard_scrolled_before_it_moved(
    game, keys, fake_ticks
):
    """Only the drag's own pan is undone."""
    start_placing(game)
    before = offset(game)
    right_press(game, (900, 500))
    keys.held = {D}
    frame(game, fake_ticks)
    keys.held = set()
    right_move(game, (880, 490))
    right_release(game, (880, 490))
    assert not game.tower_controller.is_construct_mode()
    assert close(offset(game) - before, (-STEP_PX, 0))


def test_a_quick_short_pan_with_nothing_to_cancel_stays(game):
    before = offset(game)
    right_drag(game, (900, 500), (880, 490))
    right_release(game, (880, 490))
    assert close(offset(game) - before, (-20, -10))


# ── the keyboard camera ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "pressed, expected",
    [
        ([W], (0, 1)),  # the map moves down: the view goes up
        ([UP], (0, 1)),
        ([S], (0, -1)),
        ([DOWN], (0, -1)),
        ([A], (1, 0)),
        ([LEFT], (1, 0)),
        ([D], (-1, 0)),
        ([RIGHT], (-1, 0)),
    ],
)
def test_a_held_key_scrolls_that_way_at_the_scroll_speed(
    game, keys, fake_ticks, pressed, expected
):
    keys.held = set(pressed)
    assert scrolled(game, fake_ticks) == Vector2(expected) * STEP_PX


def test_two_directions_go_diagonally_at_the_same_total_speed(game, keys, fake_ticks):
    for pair in ([W, D], [UP, LEFT], [S, A], [DOWN, RIGHT], [W, RIGHT], [A, DOWN]):
        keys.held = set(pair)
        moved = scrolled(game, fake_ticks)
        assert moved.length() == pytest.approx(STEP_PX)
        assert abs(moved.x) == pytest.approx(abs(moved.y))


def test_opposite_keys_cancel_out(game, keys, fake_ticks):
    for pair in ([W, S], [UP, DOWN], [A, D], [LEFT, RIGHT], [W, DOWN], [A, RIGHT]):
        keys.held = set(pair)
        assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    keys.held = {A, D, W}  # one axis canceled, the other goes straight
    assert close(scrolled(game, fake_ticks), Vector2(0, STEP_PX))
    keys.held = {A, D, W, S}
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))


def test_a_letter_and_its_arrow_together_are_not_twice_as_fast(game, keys, fake_ticks):
    keys.held = {W, UP}
    assert close(scrolled(game, fake_ticks), Vector2(0, STEP_PX))
    keys.held = {W, UP, A, LEFT}
    moved = scrolled(game, fake_ticks)
    assert moved.length() == pytest.approx(STEP_PX)


def test_the_scroll_speed_setting_sets_the_keyboard_speed(game, keys, fake_ticks):
    keys.held = {D}
    for percent in (25, 50, 100, 150, 200):
        game.set_camera_speed("scroll_speed", percent)
        assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX * percent / 100)


def test_the_keyboard_ignores_the_edge_scroll_checkbox(game, keys, fake_ticks):
    game.set_toggle("edge_scroll", False)
    keys.held = {D}
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX)


def test_the_speed_does_not_depend_on_the_frame_rate(game, keys, fake_ticks):
    keys.held = {D, S}
    totals = []
    for frames in (1, 4, 20, 100):
        game.camera.center_on((1500, 1000))
        before = offset(game)
        for _ in range(frames):
            frame(game, fake_ticks, 200 // frames)
        totals.append(offset(game) - before)
    for total in totals[1:]:
        assert close(total, totals[0])
    assert totals[0].length() == pytest.approx(200 / TICK_MS * 10)


def test_a_long_stall_is_capped_like_the_edge_scroll(game, keys, fake_ticks):
    keys.held = {D}
    moved = scrolled(game, fake_ticks, 10_000)
    assert moved.x == pytest.approx(-250 / TICK_MS * 10)  # MAX_FRAME_MS


@pytest.mark.parametrize("held, axis", [({A}, 0), ({D}, 0), ({W}, 1), ({S}, 1)])
def test_the_map_stops_at_its_edges(game, keys, fake_ticks, held, axis):
    keys.held = held
    for _ in range(400):
        frame(game, fake_ticks)
    camera = game.camera
    top_left = offset(game)
    bottom_right = camera.world_to_screen((game.map_width, game.map_height))
    assert top_left.x <= 0 and top_left.y <= 0
    assert bottom_right.x >= camera.rect.width and bottom_right.y >= camera.rect.height
    stuck = offset(game)
    frame(game, fake_ticks)
    assert offset(game) == stuck
    assert (
        min(abs(top_left[axis]), abs(bottom_right[axis] - camera.rect.size[axis]))
        < 1e-6
    )


def test_it_works_while_the_run_is_paused_and_while_it_runs(game, keys, fake_ticks):
    keys.held = {D}
    assert not game.game_state.is_started
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX)
    game._set_started(True)
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX)


def test_it_works_while_placing_a_tower(game, keys, fake_ticks):
    game.tower_controller.buying_tower_type = 2
    keys.held = {A}
    assert scrolled(game, fake_ticks).x == pytest.approx(STEP_PX)
    assert game.tower_controller.buying_tower_type == 2  # nothing was canceled


def test_the_keys_do_nothing_else_in_a_battle(game, keys, fake_ticks):
    """No other battle control uses W, A, S, D or the arrows: pressing them
    changes neither the run nor the placement."""
    tower = a_tower(game)
    game.game_state.selected_tower = tower
    game.tower_controller.buying_tower_type = 2
    money, started, speed = (
        game.game_state.money,
        game.game_state.is_started,
        game.game_state.speed,
    )
    for key in (W, A, S, D, UP, DOWN, LEFT, RIGHT):
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))
        game.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=0))
    assert game.game_state.selected_tower is tower
    assert game.tower_controller.buying_tower_type == 2
    assert (
        game.game_state.money,
        game.game_state.is_started,
        game.game_state.speed,
    ) == (
        money,
        started,
        speed,
    )


@pytest.mark.parametrize("popup", ["pause", "victory", "gameover"])
def test_it_does_nothing_while_a_popup_is_open(game, keys, fake_ticks, popup):
    keys.held = {D, S}
    if popup == "pause":
        game._open_pause_menu()
    elif popup == "victory":
        game.victory_panel.open()
    else:
        game.game_over_panel.open()
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    if popup == "pause":
        game._close_pause_menu()
    else:
        game.victory_panel.close()
        game.game_over_panel.close()
    assert scrolled(game, fake_ticks).length() == pytest.approx(STEP_PX)


@pytest.mark.parametrize("page", ["main_menu", "play_menu", "settings", "credits"])
def test_it_does_nothing_on_the_menu_pages(game, keys, fake_ticks, page):
    keys.held = {D}
    game.panel_manager.current_panel = page
    before = offset(game)
    frame(game, fake_ticks)
    frame(game, fake_ticks)
    assert offset(game) == before


def test_it_does_nothing_while_the_window_has_no_focus(game, keys, fake_ticks, focus):
    keys.held = {D}
    focus["focused"] = False
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    focus["focused"] = True
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX)


def test_it_does_nothing_while_a_right_drag_is_in_progress(game, keys, fake_ticks):
    right_drag(game, (900, 500), (800, 450))
    assert game.camera.is_dragging
    keys.held = {D}
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    right_release(game, (800, 450))
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX)


@pytest.mark.parametrize(
    "mod",
    [
        pygame.KMOD_LCTRL,
        pygame.KMOD_RCTRL,
        pygame.KMOD_LALT,
        pygame.KMOD_RALT,
        pygame.KMOD_LMETA,
        pygame.KMOD_RMETA,
        pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT,
    ],
)
def test_the_keys_scroll_with_ctrl_alt_or_meta_reported_as_held(
    game, keys, fake_ticks, mod
):
    """A modifier whose key-up never arrived stays "held" in SDL (#254): it must
    not stop the camera keys."""
    keys.held = {D, W}
    keys.mods = mod
    assert scrolled(game, fake_ticks).length() == pytest.approx(STEP_PX)


def test_a_key_released_while_something_else_had_the_input_is_not_stuck(
    game, keys, fake_ticks, focus
):
    """The state is read each frame, so a release no event told us about
    (focus lost, a popup, another page) leaves nothing held."""
    keys.held = {D}
    game._open_pause_menu()
    frame(game, fake_ticks)
    keys.held = set()  # released behind the popup: no KEYUP reached the game
    game._close_pause_menu()
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))
    keys.held = {D}
    focus["focused"] = False
    frame(game, fake_ticks)
    keys.held = set()
    focus["focused"] = True
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))


def test_the_key_state_alone_decides_not_the_key_events(game, keys, fake_ticks):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=D, mod=0))
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))  # not held: nothing
    keys.held = {D}
    game.handle_event(pygame.event.Event(pygame.KEYUP, key=D, mod=0))
    assert scrolled(game, fake_ticks).x == pytest.approx(
        -STEP_PX
    )  # still held: scrolls


# ── the keyboard and the edge scroll together ────────────────────────────────


def test_edge_scroll_and_keys_in_one_direction_do_not_add_up(
    game, keys, mouse, fake_ticks
):
    move_mouse(game, mouse, right_edge(game))
    keys.held = {D}
    assert close(scrolled(game, fake_ticks), Vector2(-STEP_PX, 0))
    keys.held = {D, S}  # S is another axis: it adds, within its own limit
    moved = scrolled(game, fake_ticks)
    assert moved.x == pytest.approx(-STEP_PX)
    assert moved.y == pytest.approx(-STEP_PX / math.sqrt(2))


def test_a_corner_with_diagonal_keys_stays_within_the_speed_on_each_axis(
    game, keys, mouse, fake_ticks
):
    move_mouse(game, mouse, bottom_right(game))  # bottom right
    keys.held = {D, S}
    moved = scrolled(game, fake_ticks)
    assert abs(moved.x) <= STEP_PX + 1e-9 and abs(moved.y) <= STEP_PX + 1e-9


def test_opposite_edge_scroll_and_keys_cancel(game, keys, mouse, fake_ticks):
    move_mouse(game, mouse, right_edge(game))  # edge: the map moves left
    keys.held = {A}  # key: the map moves right
    assert close(scrolled(game, fake_ticks), Vector2(0, 0))


def test_the_edge_scroll_caps_with_a_slower_scroll_speed_too(
    game, keys, mouse, fake_ticks
):
    game.set_camera_speed("scroll_speed", 50)
    move_mouse(game, mouse, right_edge(game))
    keys.held = {D}
    assert scrolled(game, fake_ticks).x == pytest.approx(-STEP_PX / 2)


# ── the step is exact ────────────────────────────────────────────────────────


@pytest.mark.parametrize("scale", [0.5, 1.0, 1.7, 2.0])
@pytest.mark.parametrize("size", [(1400, 900), (1281, 721)])
def test_small_steps_add_up_without_drift_or_rounding_loss(scale, size):
    camera = Camera(Rect(0, 0, *size), 3008, 2176)
    camera.scale = scale
    camera.center_on((1500, 1000))
    start = camera.world_to_screen((0, 0))
    direction = (1, 1)
    expected = Vector2(-1, -1).normalize() * 0.013 * 5000
    for _ in range(5000):
        keyboard_camera.scroll(camera, direction, 0.013, Vector2())
    assert close(camera.world_to_screen((0, 0)) - start, expected)
    # A step and its reverse bring the map back exactly (to float precision).
    camera.center_on((1500, 1000))
    start = camera.world_to_screen((0, 0))
    keyboard_camera.scroll(camera, (1, 0), 0.001, Vector2())
    keyboard_camera.scroll(camera, (-1, 0), 0.001, Vector2())
    assert close(camera.world_to_screen((0, 0)), start, 1e-9)


def test_the_center_is_the_exact_middle_of_an_odd_sized_viewport():
    camera = Camera(Rect(0, 0, 1281, 721), 3008, 2176)
    camera.center_on((1500.25, 1000.75))
    assert close(keyboard_camera.center_of(camera), (1500.25, 1000.75), 1e-9)


def test_scroll_with_no_keys_or_no_step_moves_nothing():
    camera = Camera(Rect(0, 0, 800, 600), 3008, 2176)
    camera.center_on((1500, 1000))
    before = camera.world_to_screen((0, 0))
    keyboard_camera.scroll(camera, (0, 0), 10, Vector2())
    keyboard_camera.scroll(camera, (1, 0), 0, Vector2())
    assert camera.world_to_screen((0, 0)) == before


def test_direction_reads_the_key_state(keys):
    keys.held = {W, D}
    assert keyboard_camera.direction(KeyBindings()) == (1, -1)
    keys.held = {LEFT, DOWN}
    assert keyboard_camera.direction(KeyBindings()) == (-1, 1)
    keys.mods = pygame.KMOD_LALT
    assert keyboard_camera.direction(KeyBindings()) == (-1, 1)  # modifiers ignored


# ── review round: events carry their own position ────────────────────────────


def test_a_press_motion_and_release_in_one_frame_pan_with_nothing_to_cancel(game):
    """`mouse.position` is the frame's first reading (MIDDLE), the events
    after it are not: the camera must use their own positions."""
    before = offset(game)
    right_press(game, (900, 500))
    right_move(game, (860, 500))
    right_release(game, (860, 500))
    assert game.mouse.position == MIDDLE
    assert close(offset(game) - before, (-40, 0))


def test_the_last_motion_of_a_drag_is_applied_when_the_mouse_stops(game):
    before = offset(game)
    right_press(game, (900, 500))
    right_move(game, (850, 480))
    right_move(game, (800, 450))  # the mouse stops here: no later motion
    assert close(offset(game) - before, (-100, -50))


def test_a_plain_right_click_in_one_frame_still_cancels(game):
    game.tower_controller.buying_tower_type = 2
    right_press(game, (900, 500))
    right_release(game, (900, 500))
    assert game.tower_controller.buying_tower_type == 0


def test_a_scaled_and_offset_window_pans_by_the_canvas_distance(game, fake_ticks):
    """The window is smaller than the canvas and letterboxed: event positions
    are window pixels; the engine's mouse converts them (offset, then scale)."""
    game.mouse.scale = (2.0, 2.0)
    game.mouse.offset = (10.0, 20.0)
    game.tower_controller.buying_tower_type = 2
    before = offset(game)
    right_press(game, (60, 70))  # canvas (100, 100)
    right_move(game, (30, 60))  # canvas (40, 80)
    hold(fake_ticks)
    right_release(game, (30, 60))
    assert close(offset(game) - before, (-60, -20))
    assert game.tower_controller.buying_tower_type == 2


def test_the_wheel_zooms_about_the_live_cursor_in_a_scaled_window(game, mouse):
    game.mouse.scale = (2.0, 2.0)
    game.mouse.offset = (10.0, 20.0)
    mouse["pos"] = (210, 220)  # canvas (400, 400), the live position
    anchor = game.camera.screen_to_world((400, 400))
    raw(game, pygame.MOUSEWHEEL, x=0, y=1)
    assert game.camera.scale != 1.0
    assert close(game.camera.screen_to_world((400, 400)), anchor, 1e-6)


# ── a drag cut short by a popup ──────────────────────────────────────────────


def test_a_drag_interrupted_by_the_pause_menu_is_not_a_click_when_released(
    game, fake_ticks
):
    game.tower_controller.buying_tower_type = 2
    right_drag(game, (900, 500), (800, 450))
    game._open_pause_menu()
    frame(game, fake_ticks)
    game._close_pause_menu()
    frame(game, fake_ticks)
    right_release(game, (800, 450))  # the button was held all along
    assert game.tower_controller.buying_tower_type == 2


def test_a_drag_interrupted_by_focus_loss_is_not_a_click_when_released(
    game, fake_ticks, focus
):
    game.tower_controller.buying_tower_type = 2
    right_drag(game, (900, 500), (800, 450))
    focus["focused"] = False
    frame(game, fake_ticks)
    focus["focused"] = True
    frame(game, fake_ticks)
    right_release(game, (800, 450))
    assert game.tower_controller.buying_tower_type == 2


def test_a_release_during_the_popup_leaves_the_next_plain_click_alone(game, fake_ticks):
    right_drag(game, (900, 500), (800, 450))
    game._open_pause_menu()
    frame(game, fake_ticks)
    right_release(game, (800, 450))  # the popup gets it
    game._close_pause_menu()
    game.tower_controller.buying_tower_type = 2
    right_press(game, (700, 400))
    right_release(game, (700, 400))
    assert game.tower_controller.buying_tower_type == 0


def test_a_release_lost_outside_the_window_does_not_swallow_a_later_click(game):
    right_drag(game, (900, 500), (800, 450))  # and no release ever arrives
    game.tower_controller.buying_tower_type = 2
    right_press(game, (700, 400))  # the next press starts afresh
    right_release(game, (700, 400))
    assert game.tower_controller.buying_tower_type == 0


def test_a_press_not_yet_a_drag_is_dropped_by_a_popup(game, fake_ticks):
    """After the popup closes, the next motion must not jump the map by the
    whole distance from where the press was."""
    right_press(game, (900, 500))
    game._open_pause_menu()
    frame(game, fake_ticks)
    right_move(game, (500, 300))  # the popup gets it, with the button held
    game._close_pause_menu()
    frame(game, fake_ticks)
    before = offset(game)
    right_move(game, (501, 300))
    assert close(offset(game) - before, (0, 0))


@pytest.mark.parametrize("how", ["page", "focus"])
def test_a_press_not_yet_a_drag_is_dropped_by_a_page_or_focus_loss(
    game, fake_ticks, focus, how
):
    right_press(game, (900, 500))
    if how == "page":
        game.panel_manager.current_panel = "main_menu"
    else:
        focus["focused"] = False
    frame(game, fake_ticks)
    game.panel_manager.current_panel = "game"
    focus["focused"] = True
    frame(game, fake_ticks)
    before = offset(game)
    right_move(game, (300, 200))
    assert close(offset(game) - before, (0, 0))


def test_the_camera_is_not_reset_every_frame_without_a_held_right_button(
    game, fake_ticks, monkeypatch
):
    writes = []
    original = type(game.camera).drag_pan_enabled.fset
    monkeypatch.setattr(
        type(game.camera),
        "drag_pan_enabled",
        type(game.camera).drag_pan_enabled.setter(
            lambda camera, value: (writes.append(value), original(camera, value))
        ),
    )
    game._open_pause_menu()
    for _ in range(5):
        frame(game, fake_ticks)
    assert writes == []


# ── edge scroll behind the victory and game-over popups ─────────────────────


@pytest.mark.parametrize("popup", ["victory_panel", "game_over_panel"])
def test_edge_scroll_stops_behind_the_victory_and_game_over_popups(
    game, mouse, fake_ticks, popup
):
    move_mouse(game, mouse, right_edge(game))
    assert scrolled(game, fake_ticks).x < 0
    getattr(game, popup).open()
    assert close(scrolled(game, fake_ticks), (0, 0))
    getattr(game, popup).close()
    assert scrolled(game, fake_ticks).x < 0


# ── a right press on the HUD ─────────────────────────────────────────────────


def hud_point(game) -> tuple[int, int]:
    point = game.panel_manager["game"]["start_pause_button"].rect.center
    assert game.tower_controller.is_over_ui(point)
    return point


def test_a_right_drag_that_starts_on_the_hud_does_not_pan(game):
    start = hud_point(game)
    before = offset(game)
    right_press(game, start)
    right_move(game, (start[0] - 100, start[1] - 100))
    assert not game.camera.is_dragging
    assert close(offset(game) - before, (0, 0))


def test_a_plain_right_click_on_the_hud_still_cancels(game):
    game.tower_controller.buying_tower_type = 2
    point = hud_point(game)
    right_press(game, point)
    right_release(game, point)
    assert game.tower_controller.buying_tower_type == 0


def test_a_press_on_the_hud_drops_a_drag_the_camera_still_held(game):
    right_drag(game, (900, 500), (800, 450))  # its release never came
    start = hud_point(game)
    right_press(game, start)
    before = offset(game)
    right_move(game, (start[0] - 100, start[1] - 100))
    assert close(offset(game) - before, (0, 0))


def test_a_drag_that_starts_on_the_map_may_pass_over_the_hud(game, fake_ticks):
    game.tower_controller.buying_tower_type = 2
    end = hud_point(game)
    start = (end[0] - 300, end[1])
    assert not game.tower_controller.is_over_ui(start), start
    before = offset(game)
    right_press(game, start)
    right_move(game, end)
    hold(fake_ticks)
    right_release(game, end)
    assert close(offset(game) - before, (300, 0))
    assert game.tower_controller.buying_tower_type == 2
