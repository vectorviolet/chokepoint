"""The ON/OFF settings as checkboxes (#233) and the Play and Credits pages
without their titles (#234), on a real Game (saves in a temporary directory).

How the rows look and line up at every scale and language is in
`test_settings_layout.py`; the browser's Fullscreen box is in `test_web.py`."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from app.settings_tabs import CHECKED, SETTINGS_TABS, TOGGLE_SETTINGS
from pygamine import SaveStore
from ui.game_cursor import HAND, POINTER

KEYS = {
    tab.key: [r.name for r in tab.rows if r.area is not None and r.platform != "web"]
    for tab in SETTINGS_TABS
}
ALL = [(tab, key) for tab, keys in KEYS.items() for key in keys]


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


def panel(game):
    return game.panel_manager["settings"]


def open_tab(game, tab):
    game.settings_screen.open("main_menu")
    game.settings_screen.show_tab(tab)


def mouse(game, kind, pos, **extra):
    game.mouse.position = pos
    game.handle_event(pygame.event.Event(kind, pos=pos, **extra))


def click(game, pos):
    mouse(game, pygame.MOUSEBUTTONDOWN, pos, button=1)
    mouse(game, pygame.MOUSEBUTTONUP, pos, button=1)


def key_up(game, code):
    """A whole press: a release only counts if the key went down here."""
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(pygame.event.Event(kind, key=code))
    game.update()


def box(game, key):
    return panel(game)[f"{key}_check_button"]


def focus(game, name):
    for b in game.settings_screen.controller.buttons:
        b.focused = False
    panel(game)[name].focused = True


def test_every_toggle_has_exactly_one_checkbox_row():
    keys = [key for _, key in ALL]
    assert sorted(keys) == sorted(TOGGLE_SETTINGS)


@pytest.mark.parametrize("tab, key", ALL)
def test_the_box_shows_the_setting_and_every_click_on_the_row_switches_it_once(
    game, tab, key
):
    open_tab(game, tab)
    start = game.toggles[key]
    assert (box(game, key).state == CHECKED) is start
    row = panel(game)[f"{key}_row"].rect
    checkbox = box(game, key).rect
    points = [
        checkbox.center,  # the box: once, not once for it and once for the row
        (row.left + 5, row.centery),  # the far end of the name
        (row.centerx, row.centery),
        (checkbox.left - 40, row.centery),  # next to the box
        (row.right - 3, row.bottom - 3),
    ]
    expected = start
    for point in points:
        click(game, point)
        expected = not expected
        assert game.toggles[key] is expected, point
        assert (box(game, key).state == CHECKED) is expected, point
    # One click switches one setting: the others kept their values.
    others = {k: v for k, v in game.toggles.items() if k != key}
    assert others == {k: v for k, v in game._default_toggles.items() if k != key}


@pytest.mark.parametrize("tab, key", ALL[:2] + ALL[-1:])
def test_a_click_that_starts_or_ends_off_the_row_switches_nothing(game, tab, key):
    open_tab(game, tab)
    before = dict(game.toggles)
    row = panel(game)[f"{key}_row"].rect
    other = next(panel(game)[f"{name}_row"].rect for name in KEYS[tab] if name != key)
    inside, outside = (row.centerx, row.centery), (other.centerx, 5)
    # Pressed on the row, released away from it ...
    mouse(game, pygame.MOUSEBUTTONDOWN, inside, button=1)
    mouse(game, pygame.MOUSEBUTTONUP, outside, button=1)
    # ... and pressed away, released on the row.
    mouse(game, pygame.MOUSEBUTTONDOWN, outside, button=1)
    mouse(game, pygame.MOUSEBUTTONUP, inside, button=1)
    assert game.toggles == before


def test_the_right_mouse_button_does_nothing(game):
    open_tab(game, "display")
    before = dict(game.toggles)
    pos = box(game, "show_fps").rect.center
    mouse(game, pygame.MOUSEBUTTONDOWN, pos, button=3)
    mouse(game, pygame.MOUSEBUTTONUP, pos, button=3)
    assert game.toggles == before


def test_a_checkbox_has_one_keyboard_stop_and_enter_and_space_switch_it(game):
    open_tab(game, "display")
    names = [
        game.settings_screen.tabs.name_of(b)
        for b in game.settings_screen.tabs.focus_order()
    ]
    for key in KEYS["display"]:
        assert names.count(f"{key}_check_button") == 1
        assert f"{key}_row_button" not in names  # the click area takes no focus
        assert f"{key}_back_button" not in names and f"{key}_next_button" not in names
    focus(game, "show_fps_check_button")
    for code in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RETURN):
        was = game.toggles["show_fps"]
        key_up(game, code)
        assert game.toggles["show_fps"] is (not was), code  # once per key press
        assert (box(game, "show_fps").state == CHECKED) is (not was)


def move(game, pos):
    """The mouse moves to `pos` (one frame later, as in the game)."""
    mouse(game, pygame.MOUSEMOTION, pos, rel=(0, 0), buttons=(0, 0, 0))
    game.update()


def press(game, code):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        game.handle_event(pygame.event.Event(kind, key=code, mod=0, unicode=""))
    game.update()


# Where the keyboard focus can be when the mouse comes to a row: Reset, Back, a
# tab, another row's box and another row's arrow.
FOCUS_STARTS = [
    "reset",
    "back",
    "tab_audio_button",
    "tab_display_button",
    "show_fps_check_button",
    "frame_rate_next_button",
]


@pytest.mark.parametrize("start", FOCUS_STARTS)
@pytest.mark.parametrize("code", [pygame.K_SPACE, pygame.K_RETURN])
def test_after_hovering_and_clicking_a_checkbox_rows_name_space_and_enter_switch_that_row(
    game, monkeypatch, start, code
):
    open_tab(game, "display")
    resets = []
    monkeypatch.setattr(game, "reset_settings", lambda: resets.append(1))
    monkeypatch.setattr(game.settings_screen, "leave", lambda: resets.append("back"))
    game.set_toggle("reduce_flashing", False)
    game.set_toggle("show_fps", True)
    before = dict(game.toggles)
    p = panel(game)
    move(game, p[start].rect.center)  # the focus is where the mouse passed last
    row = p["reduce_flashing_row"].rect
    name = (row.left + 60, row.centery)
    move(game, name)
    assert game.settings_screen.focused_button() == "reduce_flashing_check_button"
    click(game, name)
    assert game.toggles["reduce_flashing"] is True
    press(game, code)
    assert game.toggles["reduce_flashing"] is False  # the lit row, once
    assert {**game.toggles, "reduce_flashing": True} == {
        **before,
        "reduce_flashing": True,
    }  # nothing else changed
    assert resets == []  # neither Reset nor Back ran
    assert game.panel_manager.current_panel == "settings"
    assert game.settings_screen.tabs.active == "display"


@pytest.mark.parametrize("start", ["reset", "back", "tab_audio_button"])
@pytest.mark.parametrize("target", ["frame_rate", "master_volume"])
@pytest.mark.parametrize("code", [pygame.K_SPACE, pygame.K_RETURN])
def test_enter_and_space_never_reset_or_leave_while_a_value_or_slider_row_is_lit(
    game, monkeypatch, start, target, code
):
    """The same for rows with no box: the mouse is over the name of a
    `< value >` or slider row while the focus is on Reset, Back or a tab."""
    open_tab(game, "audio" if target == "master_volume" else "display")
    resets = []
    monkeypatch.setattr(game, "reset_settings", lambda: resets.append("reset"))
    monkeypatch.setattr(game.settings_screen, "leave", lambda: resets.append("back"))
    p = panel(game)
    move(game, p[start].rect.center)
    row = p[f"{target}_row"].rect
    move(game, (row.left + 60, row.centery))
    assert p["settings_backdrop"].hot_row is not None
    before = (dict(game.toggles), game.frame_rate)
    press(game, code)
    assert resets == []
    assert (dict(game.toggles), game.frame_rate) == before
    assert game.panel_manager.current_panel == "settings"
    assert game.settings_screen.tabs.active == (
        "audio" if target == "master_volume" else "display"
    )


def test_the_keyboard_is_not_pulled_back_to_the_row_under_a_resting_mouse(game):
    open_tab(game, "display")
    row = panel(game)["show_fps_row"].rect
    move(game, (row.left + 60, row.centery))
    assert game.settings_screen.focused_button() == "show_fps_check_button"
    press(game, pygame.K_DOWN)
    assert game.settings_screen.focused_button() == "reduce_flashing_check_button"
    for _ in range(5):  # frames with the mouse resting on the first row
        game.update()
    assert game.settings_screen.focused_button() == "reduce_flashing_check_button"
    press(game, pygame.K_RETURN)  # acts on the focused row, as the lit one
    assert game.toggles["reduce_flashing"] is True
    assert game.toggles["show_fps"] is False


def test_down_walks_from_one_box_to_the_next_in_one_step(game):
    open_tab(game, "display")
    focus(game, "show_fps_check_button")
    key_up(game, pygame.K_DOWN)
    assert game.settings_screen.focused_button() == "reduce_flashing_check_button"
    key_up(game, pygame.K_UP)
    assert game.settings_screen.focused_button() == "show_fps_check_button"


def test_enter_never_switches_a_row_other_than_the_lit_one(game):
    open_tab(game, "display")
    focus(game, "show_fps_check_button")
    before = dict(game.toggles)
    other = panel(game)["version_label_row"].rect
    pos = (other.left + 60, other.centery)  # the name of another row
    mouse(game, pygame.MOUSEMOTION, pos, rel=(0, 0), buttons=(0, 0, 0))
    game.update()
    key_up(game, pygame.K_RETURN)
    key_up(game, pygame.K_SPACE)
    assert game.toggles == before


@pytest.mark.parametrize("how", ["scale", "resize"])
def test_the_focused_box_and_its_state_survive_a_rebuild(game, how):
    open_tab(game, "game")
    game.set_toggle("show_tower_ranges_while_placing", True)
    focus(game, "show_tower_ranges_while_placing_check_button")
    old = box(game, "show_tower_ranges_while_placing")
    if how == "scale":
        game._set_ui_scale(125)
    else:
        size = (1280, 720)
        game.window = pygame.Surface(size)
        game.set_size(size)
        game.on_canvas_resized(size)
    new = box(game, "show_tower_ranges_while_placing")
    assert new is not old
    assert game.settings_screen.controller.focused is new
    assert new.state == CHECKED
    key_up(game, pygame.K_RETURN)  # still works after the rebuild
    assert game.toggles["show_tower_ranges_while_placing"] is False
    assert new.state is None


def test_reset_puts_every_box_back_to_its_default(game):
    for key in TOGGLE_SETTINGS:
        game.set_toggle(key, not game._default_toggles[key])
    open_tab(game, "display")
    click(game, panel(game)["reset"].rect.center)
    assert game.toggles == game._default_toggles
    for tab in ("display", "game"):
        game.settings_screen.show_tab(tab)
        for key in KEYS[tab]:
            assert (box(game, key).state == CHECKED) is game._default_toggles[key], key


def test_the_toggles_keep_their_saved_keys(game):
    game.set_toggle("show_fps", True)
    game.save_settings()
    saved = game.settings_store.load()
    assert saved["show_fps"] is True
    assert set(TOGGLE_SETTINGS) <= set(saved)


def test_the_hand_shows_over_the_whole_row_and_only_the_current_tabs(game):
    open_tab(game, "display")
    row = panel(game)["show_fps_row"].rect
    for point in ((row.left + 5, row.centery), box(game, "show_fps").rect.center):
        game.mouse.position = point
        assert game.game_cursor.update(panel(game), point, None) == HAND
    below = (row.centerx, panel(game)["settings_backdrop"].rect.bottom - 5)
    assert game.game_cursor.update(panel(game), below, None) == POINTER
    # The GAME tab's rows are not there while DISPLAY is open.
    skip = panel(game)["skip_intro_row"].rect
    assert not panel(game)["skip_intro_row_button"].active
    click(game, (skip.left + 5, skip.centery))
    assert game.toggles["skip_intro"] is False


def test_the_four_looks_differ_and_an_empty_box_never_outshines_a_checked_one(game):
    open_tab(game, "display")
    b = box(game, "show_fps")

    def brightness(surface):
        r, g, bl = pygame.transform.average_color(surface)[:3]
        return (r + g + bl) / 3

    looks = {
        (state, hover): b._hover_images[state] if hover else b.images[state]
        for state in (None, CHECKED)
        for hover in (False, True)
    }
    pixels = {k: pygame.image.tobytes(v, "RGBA") for k, v in looks.items()}
    assert len(set(pixels.values())) == 4
    for hover in (False, True):
        empty, checked = looks[(None, hover)], looks[(CHECKED, hover)]
        assert brightness(empty) < brightness(checked), hover
    # An empty box that is hovered or focused is still not a checked one.
    assert brightness(looks[(None, True)]) < brightness(looks[(CHECKED, False)])
    # And hover or focus is visible on each: it is not the plain picture.
    assert pixels[(None, True)] != pixels[(None, False)]
    assert pixels[(CHECKED, True)] != pixels[(CHECKED, False)]
    b.focused = True
    assert b._active_surface is b._hover_images[None]


# ── the Play and Credits pages (#234) ─────────────────────────────────────────


def test_the_play_page_has_no_title_and_continue_sits_where_play_does(game):
    main = game.panel_manager["main_menu"]
    play = game.panel_manager["play_menu"]
    assert "play_menu_title_text" not in play
    assert play["continue_game"].rect.topleft == main["play"].rect.topleft
    step = main["credits"].rect.top - main["play"].rect.top
    assert play["new_game"].rect.top - play["continue_game"].rect.top == step
    assert play["back"].rect.top - play["new_game"].rect.top == step
    assert play["back"].rect.topleft == main["settings"].rect.topleft


def test_one_click_on_play_never_also_clicks_continue(game, monkeypatch):
    monkeypatch.setattr(game, "_has_saved_game", lambda: True)
    monkeypatch.setattr(game, "_load_game", lambda: pytest.fail("Continue clicked"))
    monkeypatch.setattr(game, "_start_new_game", lambda: pytest.fail("New game"))
    play = game.panel_manager["main_menu"]["play"].rect.center
    click(game, play)
    assert game.panel_manager.current_panel == "play_menu"
    # The mouse rests on Continue now; the release that opened the page is gone.
    game.update()
    assert game.panel_manager.current_panel == "play_menu"


def test_one_click_on_back_never_also_opens_settings(game, monkeypatch):
    game.panel_manager.current_panel = "play_menu"
    click(game, game.panel_manager["play_menu"]["back"].rect.center)
    assert game.panel_manager.current_panel == "main_menu"
    game.update()
    assert game.panel_manager.current_panel == "main_menu"  # not Settings


def test_a_second_click_on_the_same_place_does_continue(game, monkeypatch):
    monkeypatch.setattr(game, "_has_saved_game", lambda: True)
    loaded = []
    monkeypatch.setattr(game, "_load_game", lambda: loaded.append(1))
    click(game, game.panel_manager["main_menu"]["play"].rect.center)
    assert loaded == []
    click(game, game.panel_manager["play_menu"]["continue_game"].rect.center)
    assert loaded == [1]


def test_the_credits_have_no_title_and_the_gap_below_the_lockup_is_like_the_others(
    game,
):
    credits = game.panel_manager["credits"]
    scroller = credits["credits_scroller"]
    names = scroller._target_names
    assert "credits_title" not in names and "credits_title" not in credits
    assert names[0] == "credits_lockup" and names[1] == "credits_dev_title"
    targets = dict(zip(names, scroller._targets))
    lockup = targets["credits_lockup"]
    visible = lockup.require_image().get_bounding_rect()  # the logo in its box
    heading_top = targets["credits_dev_title"].rect.top
    below_logo = heading_top - (lockup.rect.top + visible.bottom)
    # The gap between a section's last line and the next heading.
    entries = [n for n in names if not n.endswith("_title") and "icon" not in n]
    gaps = [
        targets[after].rect.top - targets[before].rect.bottom
        for before, after in zip(names, names[1:])
        if before in entries and after.endswith("_title")
    ]
    assert gaps
    # (18 and 14 px when written, at 1920x1080; the old title left 130.)
    assert abs(below_logo - sum(gaps) / len(gaps)) <= 8
