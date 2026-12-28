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
    tap(game, DOWN, ENTER)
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
    assert page_focus(game) == "slot1_card"
    tap(game, pygame.K_a)
    assert page_focus(game) == "music_toggle_button"
    tap(game, RIGHT, DOWN, ENTER)
    assert game.panel_manager.current_panel == "main_menu"


def test_credits_is_left_by_keyboard(game):
    tap(game, DOWN, DOWN, ENTER)
    assert game.panel_manager.current_panel == "credits"
    assert page_focus(game) == "back"
    tap(game, UP)
    assert page_focus(game) == "music_toggle_button"
    tap(game, DOWN, ENTER)
    assert game.panel_manager.current_panel == "main_menu"


def test_opening_a_page_with_enter_presses_nothing_on_it(game):
    tap(game, DOWN, DOWN, ENTER, LEFT)  # credits, onto its music button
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


# ── one lit control with the mouse resting ───────────────────────────────────


def highlighted(objects):
    return [name for name, obj in objects.items() if getattr(obj, "highlighted", False)]


@pytest.mark.parametrize(
    ("tab", "rest_on"),
    [
        ("game", "back"),
        ("game", "show_tower_ranges_while_placing_check_button"),
        ("game", "language_next_button"),
    ],
)
def test_a_key_leaves_no_button_lit_under_the_resting_mouse(game, tab, rest_on):
    open_tab(game, tab)
    tap(game, RIGHT)
    button = settings(game)[rest_on]
    motion(game, button.rect.center)
    assert button.highlighted
    tap(game, UP)
    assert not button.highlighted or button.focused
    assert not button.hovered
    motion(game, (button.rect.centerx + 1, button.rect.centery))
    assert button.hovered  # the next motion brings it back


def leave_and_reopen(game, popup):
    opener, buttons = POPUPS[popup]
    panel = game.panel_manager["game"]
    motion(game, panel[buttons[-1]].rect.center)
    assert panel[buttons[-1]].hovered
    game.pause_panel.close()
    game.victory_panel.close()
    game.game_over_panel.close()
    game.update()
    motion(game, (2, 300))  # hidden buttons get no motion
    opener(game)
    game.update()
    return panel, buttons


@pytest.mark.parametrize("popup", POPUPS)
def test_a_reopened_popup_has_one_lit_button(game, popup):
    start_run(game)
    POPUPS[popup][0](game)
    game.update()
    panel, buttons = leave_and_reopen(game, popup)
    assert [b for b in buttons if panel[b].highlighted] == [buttons[0]]


@pytest.mark.parametrize(
    ("page", "enter"),
    [
        ("main_menu", []),
        ("play_menu", [ENTER]),
        ("credits", [DOWN, DOWN, ENTER]),
        ("thanks", []),
    ],
)
def test_a_reopened_page_has_one_lit_button(game, page, enter):
    if page == "thanks" and not web.is_web():
        return
    if page == "play_menu":
        game._start_new_game()
        game._leave_run_for_main_menu(save=True)
    pages = game.panel_manager
    if page == "thanks":
        game._open_thanks()
    else:
        tap(game, *enter)
    assert pages.current_panel == page
    game.update()
    if page == "play_menu":
        buttons = game.play_page.menu.buttons
        buttons = [b for b in buttons if b.active]
    else:
        buttons = game.menu_controllers[page].buttons
    motion(game, buttons[-1].rect.center)
    assert buttons[-1].hovered
    pages.current_panel = "settings" if page == "main_menu" else "main_menu"
    game.update()
    motion(game, (2, 300))
    buttons[0].focused, buttons[-1].focused = True, False
    pages.current_panel = page
    game.update()
    assert [b.highlighted for b in buttons].count(True) == 1


# ── a press acts where it began, or not at all ───────────────────────────────


def test_esc_is_not_undone_by_the_release_of_a_slider_key(game):
    go_to(game, "audio", "sfx_volume")
    send(game, kd(RIGHT))
    tap(game, ESC)
    send(game, ku(RIGHT))
    assert focused(game) == "tab_audio_button"


def test_a_slider_keys_release_after_down_moves_nothing(game):
    go_to(game, "audio", "music_volume")
    send(game, kd(RIGHT))
    tap(game, DOWN)
    assert focused(game) == "back"
    send(game, ku(RIGHT))
    assert focused(game) == "back"


@pytest.mark.parametrize("key", [RIGHT, DOWN, ENTER, SPACE])
def test_a_key_held_over_a_tab_change_does_nothing(game, key):
    open_tab(game, "audio")
    send(game, kd(key))
    screen(game).show_tab("game", focus_tab=True)
    send(game, ku(key))
    assert screen(game).tab == "game" and focused(game) == "tab_game_button"


@pytest.mark.parametrize("key", [RIGHT, DOWN, ENTER, SPACE])
def test_a_key_held_while_settings_closes_and_opens_does_nothing(game, key):
    open_settings(game)
    send(game, kd(key))
    tap(game, ESC)
    motion(game, game.panel_manager["main_menu"]["settings"].rect.center)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        send(
            game,
            pygame.event.Event(kind, button=1, pos=game.mouse.position),
        )
    assert game.panel_manager.current_panel == "settings"
    before = focused(game)
    send(game, ku(key))
    assert (screen(game).tab, focused(game)) == ("display", before)


@pytest.mark.parametrize("key", [ENTER, SPACE])
def test_confirm_held_as_esc_changes_the_page_presses_nothing(game, key):
    tap(game, DOWN)  # CREDITS
    tap(game, ENTER)
    send(game, kd(key))  # on Credits' Back
    tap(game, ESC)
    send(game, ku(key))  # the main menu's focus is on CREDITS
    assert game.panel_manager.current_panel == "main_menu"


def test_a_key_held_as_the_focus_is_lost_does_nothing(game, request):
    go_to(game, "controls", "scroll_speed")
    send(game, kd(DOWN))
    send(game, kd(RIGHT))
    speed = game.camera_speeds["scroll_speed"]
    if web.is_web():
        request.getfixturevalue("browser").lose_focus(back=True)
    else:
        send(game, pygame.event.Event(pygame.WINDOWFOCUSLOST))
        send(game, pygame.event.Event(pygame.WINDOWFOCUSGAINED))
    game.update()
    game.clock_ms["t"] += 10_000
    game.update()
    send(game, ku(DOWN))
    assert focused(game) == "scroll_speed"
    assert game.camera_speeds["scroll_speed"] == speed


@pytest.mark.parametrize("key", [ENTER, DOWN])
def test_a_key_held_over_a_panel_rebuild_does_nothing(game, key):
    go_to(game, "display", "show_fps_check_button")
    send(game, kd(key))
    game._set_ui_scale(80)
    game.update()
    send(game, ku(key))
    assert focused(game) == "show_fps_check_button"
    assert not game.toggles["show_fps"]


@pytest.mark.parametrize("popup", POPUPS)
def test_a_key_held_over_a_popup_opening_again_does_nothing(game, popup):
    start_run(game)
    opener, buttons = POPUPS[popup]
    opener(game)
    game.update()
    send(game, kd(DOWN))
    game.pause_panel.close()
    game.victory_panel.close()
    game.game_over_panel.close()
    game.update()
    opener(game)
    game.update()
    send(game, ku(DOWN))
    assert game.panel_manager["game"][buttons[0]].focused


def test_two_keys_held_each_act_only_where_they_began(game):
    go_to(game, "audio", "master_volume")
    send(game, kd(DOWN))
    send(game, kd(ENTER))
    send(game, ku(DOWN))
    assert focused(game) == "sfx_volume"
    send(game, ku(ENTER))
    assert focused(game) == "sfx_volume"
    # A second slider key takes over the repeat; releasing the first leaves it.
    send(game, kd(LEFT))
    send(game, kd(pygame.K_a))
    send(game, ku(LEFT))
    start = game.audio.sfx_volume()
    game.clock_ms["t"] += SLIDER_REPEAT_DELAY_MS
    game.update()
    assert game.audio.sfx_volume() < start
    send(game, ku(pygame.K_a))
    stopped = game.audio.sfx_volume()
    game.clock_ms["t"] += 10_000
    game.update()
    assert game.audio.sfx_volume() == stopped


# ── overlapping presses on one page ──────────────────────────────────────────


def overlap(game, first, second):
    """Fast typing: `second` goes down before `first` is released."""
    send(game, kd(first))
    send(game, kd(second))
    send(game, ku(first))
    send(game, ku(second))


def test_overlapped_down_and_enter_open_settings(game):
    overlap(game, DOWN, ENTER)
    assert game.panel_manager.current_panel == "settings"


@pytest.mark.parametrize("popup", POPUPS)
def test_overlapped_presses_in_a_popup_all_count(game, popup):
    start_run(game)
    opener, buttons = POPUPS[popup]
    opener(game)
    game.update()
    panel = game.panel_manager["game"]
    horizontal = panel[buttons[0]].rect.centery == panel[buttons[1]].rect.centery
    step = RIGHT if horizontal else DOWN
    overlap(game, step, pygame.K_d if horizontal else pygame.K_s)
    assert panel[buttons[min(2, len(buttons) - 1)]].focused


def test_overlapped_down_and_s_move_two_stops_on_a_settings_tab(game):
    go_to(game, "audio", "master_volume")
    overlap(game, DOWN, pygame.K_s)
    assert focused(game) == stops(game)[stops(game).index("master_volume") + 2]


def test_overlapped_down_and_enter_on_a_settings_tab_press_the_new_stop(game):
    go_to(game, "display", "show_fps_check_button")
    target = stops(game)[stops(game).index("show_fps_check_button") + 1]
    assert target == "reduce_flashing_check_button"
    overlap(game, DOWN, ENTER)
    assert game.toggles["reduce_flashing"] and not game.toggles["show_fps"]


def test_overlapped_presses_on_the_keys_tab_all_count(game):
    open_tab(game, "keys")
    tap(game, RIGHT)
    first = focused(game)
    tap(game, DOWN)
    second = focused(game)
    tap(game, DOWN)
    third = focused(game)
    tap(game, UP, UP)
    assert len({first, second, third}) == 3 and focused(game) == first
    overlap(game, DOWN, pygame.K_s)
    assert focused(game) == third
    tap(game, UP, UP)
    overlap(game, DOWN, ENTER)  # moves, then the new row waits for a key
    assert screen(game).rebinder.waiting is not None
    assert focused(game) == second


@pytest.mark.parametrize("other", [DOWN, ESC, ENTER])
@pytest.mark.parametrize("row_first", [True, False])
def test_a_held_slider_key_overlapped_with_another(game, other, row_first):
    go_to(game, "audio", "music_volume")
    before = game.audio.music_volume()
    send(game, kd(LEFT))
    send(game, kd(other))
    for key in (LEFT, other) if row_first else (other, LEFT):
        send(game, ku(key))
    expected = {DOWN: "back", ESC: "tab_audio_button", ENTER: "music_volume"}
    assert focused(game) == expected[other]
    assert game.audio.music_volume() < before
    value = game.audio.music_volume()
    game.clock_ms["t"] += 10_000
    game.update()
    assert game.audio.music_volume() == value  # the repeat ended too


# ── the last input device is kept over a panel rebuild ───────────────────────


def click_on(game, name):
    motion(game, settings(game)[name].rect.center)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        send(game, pygame.event.Event(kind, button=1, pos=game.mouse.position))


def press_f11(game):
    send(game, kd(pygame.K_F11), ku(pygame.K_F11))


@pytest.mark.parametrize("how", ["reset", "ui_scale", "resize", "f11"])
def test_after_a_mouse_click_and_a_rebuild_one_esc_leaves(game, how):
    open_settings(game)
    name = "reset" if how == "reset" else "ui_scale_next_button"
    old = screen(game).tabs
    click_on(game, name)
    if how == "reset":
        click_on(game, "reset_confirm")
    if how == "ui_scale":
        game.apply_ui_scale()
    elif how == "resize":
        game.on_canvas_resized((1280, 720))
    elif how == "f11":
        press_f11(game)
        game.on_canvas_resized((1280, 720))
    game.update()
    assert screen(game).tabs is not old
    arrows = [settings(game)[f"ui_scale_{side}_button"] for side in ("back", "next")]
    assert screen(game).tabs.mouse_mode
    assert not any(arrow.focused for arrow in arrows)
    tap(game, ESC)
    assert game.panel_manager.current_panel == "main_menu"


def test_a_keyboard_player_stays_one_over_a_rebuild(game):
    go_to(game, "display", "show_fps_check_button")
    game.on_canvas_resized((1280, 720))
    game.update()
    tap(game, ESC)
    assert focused(game) == "tab_display_button"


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
