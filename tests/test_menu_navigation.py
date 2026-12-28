"""Every menu by keyboard alone (#271), on a real Game() with real key events
(desktop and the fake browser): the Settings tabs and rows, Esc, the pages, the
popups and the keys held as one opens."""

import platform
from functools import partial

import pygame
import pytest
from pygamine import SaveStore, logs, web
from pygamine.util.localization import localization

import app.game
from app.camera_settings import STEP as SPEED_STEP
from app.game import Game
from app.menu_actions import nearest
from app.settings_screen import SLIDER_REPEAT_DELAY_MS, SLIDER_REPEAT_INTERVAL_MS
from app.settings_tabs import SETTINGS_TABS, TOGGLE_SETTINGS

TABS = [tab.key for tab in SETTINGS_TABS]
UP, DOWN, LEFT, RIGHT = pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT
ENTER, SPACE, ESC = pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    g = Game()
    g.clock_ms = fake_ticks
    return g


def kd(key):
    fields = {"key": key, "mod": 0, "unicode": "", "scancode": 0}
    return pygame.event.Event(pygame.KEYDOWN, **fields)


def ku(key):
    return pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0)


def send(game, *events):
    """The events as the loop takes them: the engine's own handling (Esc) first,
    then `Game.handle_event`, then a frame."""
    pygame.event.clear()
    for event in events:
        pygame.event.post(event)
    game._handle_events()
    game.update()


def tap(game, *keys):
    for key in keys:
        send(game, kd(key))
        send(game, ku(key))


def motion(game, position):
    game.mouse.position = position
    send(game, pygame.event.Event(pygame.MOUSEMOTION, pos=position, buttons=(0,) * 3))


def screen(game):
    return game.settings_screen


def settings(game):
    return game.panel_manager["settings"]


def focused(game):
    return screen(game).focused_button()


def open_settings(game):
    """From the main menu, with the keyboard alone."""
    tap(game, DOWN, DOWN, ENTER)
    assert game.panel_manager.current_panel == "settings"
    assert focused(game) == "tab_display_button"


def open_tab(game, key):
    """Walks the strip to `key`, opens it and stays on its button."""
    open_settings(game)
    tap(game, *[DOWN] * TABS.index(key))
    if key != "display":
        tap(game, ENTER)
    assert screen(game).tab == key and focused(game) == f"tab_{key}_button"


def stops(game):
    return screen(game).tabs.stop_names()


def lit_row(game):
    backdrop = settings(game)["settings_backdrop"]
    if backdrop.hot_row is None:
        return None
    return screen(game).tabs.tab(screen(game).tab).visible_row_names[backdrop.hot_row]


def go_to(game, key, row):
    """Opens tab `key` and walks down to the stop `row`."""
    open_tab(game, key)
    tap(game, RIGHT)
    tap(game, *[DOWN] * stops(game).index(row))
    assert focused(game) == row


# ── the tab strip and the rows ───────────────────────────────────────────────


@pytest.mark.parametrize("key", [t for t in TABS if t != "keys"])
def test_each_setting_is_one_stop_from_the_tab_down_to_back(game, key):
    open_tab(game, key)
    names = list(screen(game).tabs.tab(key).visible_row_names)
    assert len(stops(game)) == len(names)  # hidden rows are skipped
    tap(game, RIGHT)
    for index, name in enumerate(names):
        assert lit_row(game) == name
        assert focused(game) == stops(game)[index]
        tap(game, DOWN)
    assert focused(game) == "back"
    tap(game, DOWN)
    assert focused(game) == "back"
    tap(game, UP)
    assert focused(game) == stops(game)[-1]
    tap(game, DOWN, RIGHT)
    assert focused(game) == "reset"
    tap(game, LEFT)
    assert focused(game) == "back"
    tap(game, RIGHT, UP)
    assert focused(game) == stops(game)[-1]
    tap(game, *[UP] * len(names))
    assert focused(game) == f"tab_{key}_button"


def test_up_and_down_walk_the_tabs_and_the_last_leads_to_back(game):
    open_settings(game)
    for key in TABS[1:]:
        tap(game, pygame.K_s)
        assert focused(game) == f"tab_{key}_button"
    assert screen(game).tab == "display"  # walking opens nothing
    tap(game, DOWN)
    assert focused(game) == "back"
    open_tab_button = stops(game)[-1]
    tap(game, pygame.K_w)
    assert focused(game) == open_tab_button


@pytest.mark.parametrize("key", [RIGHT, pygame.K_d])
def test_right_opens_the_tab_and_enters_it(game, key):
    open_settings(game)
    tap(game, DOWN, key)
    assert screen(game).tab == "audio"
    assert focused(game) == "master_volume"


@pytest.mark.parametrize("key", [ENTER, SPACE])
def test_confirm_opens_a_tab_and_on_the_open_one_enters_it(game, key):
    open_settings(game)
    tap(game, DOWN, key)
    assert (screen(game).tab, focused(game)) == ("audio", "tab_audio_button")
    tap(game, key)
    assert focused(game) == "master_volume"


# ── changing values ──────────────────────────────────────────────────────────


def list_rows(game):
    return [
        (tab.key, row.name)
        for tab in SETTINGS_TABS
        for row in tab.visible_rows
        if row.is_arrow and row.arg == 1
    ]


def test_every_list_changes_once_per_press_as_its_arrows_do(game, monkeypatch):
    calls = []
    for handler in (
        "_cycle_window_size",
        "_cycle_window_mode",
        "_cycle_frame_rate",
        "_cycle_ui_scale",
        "_cycle_language",
    ):
        monkeypatch.setattr(
            game.settings_screen,
            handler,
            lambda step, handler=handler: calls.append((handler, step)),
        )
    for tab_key, row in list_rows(game):
        game.panel_manager.current_panel = "main_menu"
        game.menu_controllers["main_menu"].focus()
        go_to(game, tab_key, row)
        handler = f"_cycle_{row}"
        calls.clear()
        tap(game, RIGHT)
        tap(game, LEFT)
        tap(game, pygame.K_a)
        tap(game, pygame.K_d)
        assert calls == [(handler, 1), (handler, -1), (handler, -1), (handler, 1)]
        calls.clear()
        send(game, kd(RIGHT))
        game.clock_ms["t"] += 5 * SLIDER_REPEAT_DELAY_MS
        game.update()
        send(game, ku(RIGHT))
        assert calls == [(handler, 1)]  # held: still once
        tap(game, ENTER, SPACE)
        assert calls == [(handler, 1)]  # confirm does nothing on a list
        assert focused(game) == row and lit_row(game) == row


def test_the_list_values_really_change_and_are_saved(game):
    go_to(game, "display", "ui_scale")
    step = game.ui_scale_step
    tap(game, LEFT)
    assert game.ui_scale_step != step
    assert game.settings_store.load()["ui_scale"] == game.ui_scale_step
    # The delayed rebuild keeps the keyboard on the row.
    before = settings(game)["ui_scale_next_button"]
    game.apply_ui_scale()
    game.update()
    assert settings(game)["ui_scale_next_button"] is not before
    assert focused(game) == "ui_scale" and lit_row(game) == "ui_scale"
    assert settings(game)["ui_scale_next_button"].focused


def test_a_focused_list_shows_its_arrows_focused(game):
    go_to(game, "display", "ui_scale")
    arrows = [settings(game)[f"ui_scale_{n}_button"] for n in ("back", "next")]
    assert all(a.focused for a in arrows)
    tap(game, DOWN)
    assert not any(a.focused for a in arrows)


@pytest.mark.parametrize("row", ["master_volume", "sfx_volume", "music_volume"])
def test_a_volume_steps_by_five_percent(game, row):
    go_to(game, "audio", row)
    volume = getattr(game.audio, row)
    start = volume()
    tap(game, LEFT)
    assert volume() == pytest.approx(start - 0.05)
    assert settings(game)[f"{row}_slider"].value == volume()
    assert settings(game)[f"{row}_value_text"].text == f"{round(volume() * 100)}%"
    assert game.settings_store.load()[row] == volume()
    tap(game, *[LEFT] * 30)
    assert volume() == 0
    tap(game, *[pygame.K_d] * 30)
    assert volume() == 1


@pytest.mark.parametrize("row", ["scroll_speed", "drag_speed"])
def test_a_speed_steps_by_its_own_step(game, row):
    go_to(game, "controls", row)
    tap(game, RIGHT)
    assert game.camera_speeds[row] == 100 + SPEED_STEP
    tap(game, LEFT, LEFT)
    assert game.camera_speeds[row] == 100 - SPEED_STEP
    assert game.settings_store.load()[row] == 100 - SPEED_STEP


def test_a_held_slider_key_repeats_and_saves_on_release(game, monkeypatch):
    go_to(game, "controls", "scroll_speed")
    saves = []
    monkeypatch.setattr(game.settings_store, "save", saves.append)
    send(game, kd(RIGHT))
    assert game.camera_speeds["scroll_speed"] == 105
    game.clock_ms["t"] += SLIDER_REPEAT_DELAY_MS - 1
    game.update()
    assert game.camera_speeds["scroll_speed"] == 105
    game.clock_ms["t"] += 1
    game.update()
    game.clock_ms["t"] += SLIDER_REPEAT_INTERVAL_MS
    game.update()
    assert game.camera_speeds["scroll_speed"] == 115
    assert saves == []
    send(game, ku(RIGHT))
    assert [s["scroll_speed"] for s in saves] == [115]
    game.clock_ms["t"] += 10_000
    game.update()
    assert game.camera_speeds["scroll_speed"] == 115


@pytest.mark.parametrize("stop", [DOWN, ESC])
def test_the_repeat_ends_when_the_focus_leaves_the_slider(game, stop):
    go_to(game, "controls", "scroll_speed")
    send(game, kd(RIGHT))
    tap(game, stop)
    game.clock_ms["t"] += 10_000
    game.update()
    assert game.camera_speeds["scroll_speed"] == 105
    assert game.camera_speeds["drag_speed"] == 100


def test_every_checkbox_flips_with_confirm_and_ignores_left_and_right(game):
    for tab in SETTINGS_TABS:
        for row in tab.visible_rows:
            if row.arg not in TOGGLE_SETTINGS:
                continue
            game.panel_manager.current_panel = "main_menu"
            game.menu_controllers["main_menu"].focus()
            go_to(game, tab.key, row.button)
            before = game.toggles[row.arg]
            tap(game, LEFT, RIGHT)
            assert game.toggles[row.arg] == before and focused(game) == row.button
            tap(game, ENTER)
            assert game.toggles[row.arg] != before
            tap(game, SPACE)
            assert game.toggles[row.arg] == before


def test_the_web_fullscreen_row(game):
    if not web.is_web():
        return
    go_to(game, "display", "window_mode_check_button")
    tap(game, ENTER)
    assert platform.window.fullscreen_requests == [True]


def test_the_logs_row(game, monkeypatch):
    if web.is_web():
        return
    opened = []
    monkeypatch.setattr(logs, "open_logs_folder", lambda: opened.append(1))
    go_to(game, "game", "logs_open_button")
    tap(game, LEFT, RIGHT, ENTER)
    assert opened == [1]


def test_the_language_row_changes_with_left_and_right(game):
    go_to(game, "game", "language")
    tap(game, RIGHT)
    assert localization.language == "tr"
    tap(game, LEFT)
    assert localization.language == "en"


# ── Esc, and the mouse ───────────────────────────────────────────────────────


@pytest.mark.parametrize("path", [[RIGHT], [RIGHT, DOWN], [UP], ["back"], ["reset"]])
def test_esc_goes_to_the_open_tab_then_leaves(game, path):
    open_tab(game, "audio")
    if path == ["back"]:
        tap(game, RIGHT, DOWN, DOWN, DOWN)
    elif path == ["reset"]:
        tap(game, RIGHT, DOWN, DOWN, DOWN, RIGHT)
    elif path == [UP]:
        tap(game, RIGHT, UP)
        tap(game, RIGHT, DOWN)
    else:
        tap(game, *path)
    tap(game, ESC)
    assert game.panel_manager.current_panel == "settings"
    assert focused(game) == "tab_audio_button"
    tap(game, ESC)
    assert game.panel_manager.current_panel == "main_menu"


def test_esc_leaves_from_any_tab_button(game):
    open_tab(game, "audio")
    tap(game, DOWN, ESC)  # on GAME, which isn't open
    assert game.panel_manager.current_panel == "main_menu"


def test_esc_after_the_mouse_leaves_at_once(game):
    go_to(game, "audio", "sfx_volume")
    motion(game, (5, 5))
    tap(game, ESC)
    assert game.panel_manager.current_panel == "main_menu"


def test_the_close_button_leaves_at_once(game):
    go_to(game, "audio", "sfx_volume")
    send(game, pygame.event.Event(pygame.QUIT))
    assert game.panel_manager.current_panel == "main_menu"


def test_one_row_is_lit_and_the_keyboard_goes_on_from_the_mouses(game):
    go_to(game, "audio", "master_volume")
    row = settings(game)["music_volume_label_text"].rect.center
    motion(game, row)
    assert lit_row(game) == "music_volume" == focused(game)
    tap(game, UP)
    assert lit_row(game) == "sfx_volume" == focused(game)
    game.update()  # the mouse rests on the other row: it isn't pulled back
    assert lit_row(game) == "sfx_volume"


# ── KEYS ─────────────────────────────────────────────────────────────────────


def test_a_and_d_move_on_the_keys_tab(game):
    open_tab(game, "keys")
    tap(game, RIGHT)
    assert focused(game) == "move_up_key_button"
    tap(game, pygame.K_s, pygame.K_d)
    assert focused(game) == "move_right_key_button"
    tap(game, pygame.K_a, pygame.K_a)
    assert focused(game) == "move_left_key_button"
    tap(game, pygame.K_a)
    assert focused(game) == "tab_keys_button"
    tap(game, DOWN)
    assert focused(game) == "back"


@pytest.mark.parametrize("key", [pygame.K_a, pygame.K_d, LEFT, RIGHT, UP, DOWN])
def test_a_key_typed_as_a_new_binding_does_not_move_the_focus(game, key):
    open_tab(game, "keys")
    tap(game, RIGHT, ENTER)
    assert screen(game).rebinder.waiting == "move_up"
    tap(game, key)
    assert focused(game) == "move_up_key_button"


@pytest.mark.parametrize(
    ("there", "back"), [(RIGHT, LEFT), (DOWN, UP), (pygame.K_d, pygame.K_a)]
)
def test_the_swap_question_takes_every_direction(game, there, back):
    open_tab(game, "keys")
    tap(game, RIGHT, ENTER, SPACE)  # Space is Start / pause's: swap?
    yes, no = settings(game)["keys_dialog_yes"], settings(game)["keys_dialog_no"]
    assert yes.focused
    tap(game, there)
    assert no.focused and not yes.focused
    tap(game, back)
    assert yes.focused
    tap(game, ESC)
    assert screen(game).rebinder.question is None
    assert game.panel_manager.current_panel == "settings"


# ── the pages ────────────────────────────────────────────────────────────────


def page_focus(game):
    panel = game.panel_manager[game.panel_manager.current_panel]
    return next(name for name, obj in panel.items() if getattr(obj, "focused", False))


def test_the_music_button_is_a_stop_on_the_main_menu(game):
    paused = game.audio.is_music_paused
    tap(game, LEFT)
    assert page_focus(game) == "music_toggle_button"
    tap(game, ENTER)
    assert game.audio.is_music_paused != paused
    tap(game, pygame.K_d)
    assert page_focus(game) == "play"
    tap(game, UP)
    assert page_focus(game) == "music_toggle_button"
    tap(game, DOWN)
    assert page_focus(game) == "play"


def test_the_play_page_and_its_music_button(game):
    game._start_new_game()
    game._leave_run_for_main_menu(save=True)
    tap(game, ENTER)
    assert page_focus(game) == "continue_game"
    tap(game, pygame.K_a)
    assert page_focus(game) == "music_toggle_button"
    tap(game, RIGHT, DOWN, DOWN, ENTER)
    assert game.panel_manager.current_panel == "main_menu"


def test_credits_is_left_by_keyboard(game):
    tap(game, DOWN, ENTER)
    assert game.panel_manager.current_panel == "credits"
    assert page_focus(game) == "back"
    tap(game, UP)
    assert page_focus(game) == "music_toggle_button"
    tap(game, DOWN, ENTER)
    assert game.panel_manager.current_panel == "main_menu"


def test_opening_a_page_with_enter_presses_nothing_on_it(game):
    tap(game, DOWN, ENTER, LEFT)  # credits, onto its music button
    tap(game, ESC)
    paused = game.audio.is_music_paused
    tap(game, ENTER)  # credits again: focus back on Back, the music untouched
    assert game.panel_manager.current_panel == "credits"
    assert page_focus(game) == "back" and game.audio.is_music_paused == paused


# ── the popups ───────────────────────────────────────────────────────────────


POPUPS = {
    "pause": (
        lambda g: g._open_pause_menu(),
        ["pause_back", "pause_settings", "pause_music", "pause_main_menu"],
    ),
    "victory": (
        lambda g: g._trigger_victory(),
        ["victory_continue", "victory_play_again", "victory_main_menu"],
    ),
    "gameover": (
        lambda g: g._trigger_game_over(),
        ["gameover_play_again", "gameover_main_menu"],
    ),
}


def start_run(game):
    game._start_new_game()
    game.update()


def any_popup(game):
    return game._any_popup_open()


@pytest.mark.parametrize("popup", POPUPS)
def test_a_popup_has_keyboard_focus_on_its_buttons(game, popup):
    opener, buttons = POPUPS[popup]
    start_run(game)
    opener(game)
    panel = game.panel_manager["game"]
    assert panel[buttons[0]].focused
    for name in buttons[1:]:
        tap(game, DOWN)
        assert [b for b in buttons if panel[b].focused] == [name]
    tap(game, DOWN, LEFT, RIGHT)
    assert panel[buttons[-1]].focused
    for _ in buttons:
        tap(game, pygame.K_w)
    assert panel[buttons[0]].focused
    tap(game, DOWN)
    game.pause_panel.close()
    game.victory_panel.close()
    game.game_over_panel.close()
    opener(game)
    assert panel[buttons[0]].focused  # opening starts at the first again


@pytest.mark.parametrize("popup", POPUPS)
@pytest.mark.parametrize("key", [SPACE, ENTER, pygame.K_s])
def test_a_key_held_as_a_popup_opens_does_nothing(game, popup, key):
    opener, buttons = POPUPS[popup]
    start_run(game)
    send(game, kd(key))
    opener(game)
    send(game, ku(key))
    assert any_popup(game) and game.panel_manager.current_panel == "game"
    assert game.panel_manager["game"][buttons[0]].focused
    assert not game.game_state.is_started
    tap(game, ENTER)  # a press that begins after it opened counts
    assert not any_popup(game)
    # Continue starts the run; Play again leaves the new one stopped. Back puts
    # the run back as it was: Space, pressed in the battle, had started it.
    started = popup == "victory" or (popup == "pause" and key == SPACE)
    assert game.game_state.is_started == started


@pytest.mark.parametrize("popup", POPUPS)
def test_no_battle_hotkey_or_camera_key_acts_behind_a_popup(game, popup, monkeypatch):
    start_run(game)
    POPUPS[popup][0](game)
    before = (game.hud_slide.shown, game.keep_placing, game.camera.rect.copy())
    offset = game.camera.screen_to_world((100, 100))
    pressed = {pygame.K_d, pygame.K_s}
    monkeypatch.setattr(
        pygame.key,
        "get_pressed",
        lambda: type("K", (), {"__getitem__": lambda _, k: k in pressed})(),
    )
    game.clock_ms["t"] += 100
    tap(game, pygame.K_TAB, pygame.K_LSHIFT, pygame.K_1, pygame.K_d)
    assert (game.hud_slide.shown, game.keep_placing, game.camera.rect) == before
    assert game.camera.screen_to_world((100, 100)) == offset
    assert not game.tower_controller.is_construct_mode()


def test_settings_from_the_pause_menu_comes_back_to_its_button(game):
    start_run(game)
    tap(game, ESC, DOWN, ENTER)
    assert game.panel_manager.current_panel == "settings"
    tap(game, DOWN, DOWN, DOWN, DOWN, DOWN, ENTER)  # Back
    assert game.panel_manager.current_panel == "game"
    assert game.panel_manager["game"]["pause_settings"].focused
    tap(game, ESC)
    assert not game.pause_panel.is_open


def test_a_popup_keeps_its_focus_over_a_resize(game):
    start_run(game)
    tap(game, ESC, DOWN)
    game._reflow_panels(game.window.get_size())
    assert game.panel_manager["game"]["pause_settings"].focused


# ── the position rule ────────────────────────────────────────────────────────


def test_nearest_prefers_what_is_in_line_then_takes_a_corner():
    corner = pygame.Rect(0, 0, 10, 10)
    top = pygame.Rect(40, 30, 40, 10)
    below = pygame.Rect(40, 60, 40, 10)
    rects = [corner, top, below]
    assert nearest(rects, below, "up") == top
    assert nearest(rects, top, "up") == corner
    assert nearest(rects, top, "left") == corner
    assert nearest(rects, corner, "right") == top
    assert nearest(rects, corner, "down") == top
    assert nearest(rects, below, "down") is None
