"""The web build (pygbag, `sys.platform == "emscripten"`), on a real Game().

The tests pretend to be the browser: `sys.platform` says "emscripten" and
pygbag's `platform.window` is a fake page that records what the game asks of it
(open a tab, enter or leave fullscreen) and keeps a `localStorage`. Desktop
behavior is checked next to it, so the two can't drift apart."""

from functools import partial
from pathlib import Path

import pygame
import pytest

import app.game
from app.game import Game
from pygamine import SaveStore
from pygamine import web
from util.constants import FULLSCREEN_POLL_FRAMES
from app.settings_tabs import CHECKED, checkbox_row_objects, row_objects
from pygamine import Application
from util.paths import resource_root


class BlockedStorage:
    """Storage the browser refuses to touch (private or sandboxed frame)."""

    def getItem(self, key):  # noqa: N802
        raise RuntimeError("SecurityError")

    setItem = removeItem = getItem  # noqa: N815


def make_game(monkeypatch, tmp_path):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game()


@pytest.fixture
def desktop_game(monkeypatch, tmp_path, fake_ticks):
    return make_game(monkeypatch, tmp_path)


@pytest.fixture
def web_game(monkeypatch, tmp_path, fake_ticks, browser):
    return make_game(monkeypatch, tmp_path)


def click(game, obj):
    game.mouse.position = obj.rect.center
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=obj.rect.center))


def key(game, code):
    game._handle_core_event(
        pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode="", scancode=0)
    )


def settings(game):
    return game.panel_manager["settings"]


def fullscreen_checked(game) -> bool:
    """Whether the browser's Fullscreen box shows a check mark."""
    return settings(game)["window_mode_check_button"].state == CHECKED


def settle(game, browser):
    """The browser answers the pending fullscreen request and the engine's
    once-per-frame poll (not run by update()) notices."""
    browser.settle()
    game._poll_web_fullscreen()


# -- splash ---------------------------------------------------------------------


def test_desktop_builds_the_splash(desktop_game):
    assert desktop_game.splash is not None


def test_the_web_build_skips_the_splash(web_game):
    assert web_game.splash is None


# -- Exit -----------------------------------------------------------------------


def test_desktop_exit_button_quits(desktop_game, monkeypatch):
    quits = []
    monkeypatch.setattr(desktop_game, "exit", lambda: quits.append(True))
    click(desktop_game, desktop_game.panel_manager["main_menu"]["exit"])
    assert quits == [True]
    assert desktop_game.panel_manager.current_panel == "main_menu"


def test_web_exit_button_opens_the_thanks_screen_instead_of_quitting(
    web_game, monkeypatch
):
    monkeypatch.setattr(web_game, "exit", lambda: pytest.fail("the web build quit"))
    click(web_game, web_game.panel_manager["main_menu"]["exit"])
    assert web_game.panel_manager.current_panel == "thanks"


def test_web_escape_on_the_main_menu_opens_the_thanks_screen(web_game, monkeypatch):
    monkeypatch.setattr(web_game, "exit", lambda: pytest.fail("the web build quit"))
    key(web_game, pygame.K_ESCAPE)
    assert web_game.panel_manager.current_panel == "thanks"


def test_the_rate_button_opens_the_itch_page_in_a_new_tab(web_game, browser):
    web_game._open_thanks()
    click(web_game, web_game.panel_manager["thanks"]["thanks_rate"])
    assert browser.opened == [(web_game.itch_url, "_blank")]
    assert web_game.itch_url == "https://umutcanekinci.itch.io/chokepoint"
    assert web_game.panel_manager.current_panel == "thanks"  # stays on the screen


def test_back_and_escape_leave_the_thanks_screen_for_the_main_menu(web_game):
    web_game._open_thanks()
    click(web_game, web_game.panel_manager["thanks"]["thanks_back"])
    assert web_game.panel_manager.current_panel == "main_menu"

    web_game._open_thanks()
    key(web_game, pygame.K_ESCAPE)
    assert web_game.panel_manager.current_panel == "main_menu"


def test_the_thanks_screen_has_its_own_keyboard_focus(web_game):
    controller = web_game.menu_controllers["thanks"]
    panel = web_game.panel_manager["thanks"]
    assert controller.buttons == [panel["thanks_rate"], panel["thanks_back"]]


def test_the_thanks_screen_uses_the_pause_menus_green_panel(web_game):
    thanks = web_game.panel_manager["thanks"]["thanks_panel_bg"]
    pause = web_game.panel_manager["game"]["pause_panel_bg"]
    corner = pygame.Rect(0, 0, 10, 10)  # the nine-slice's pixel-exact corner
    assert pygame.image.tobytes(
        thanks.require_image().subsurface(corner), "RGBA"
    ) == pygame.image.tobytes(pause.require_image().subsurface(corner), "RGBA")
    assert abs(thanks.rect.centerx - pause.rect.centerx) <= 1  # centered like it
    assert abs(thanks.rect.centery - pause.rect.centery) <= 1


# -- DISPLAY settings -------------------------------------------------------------


def test_desktop_display_tab_is_unchanged(desktop_game):
    desktop_game.settings_screen.open("main_menu")
    p = settings(desktop_game)
    assert all(p[n].active for n in row_objects("window_size"))
    assert all(p[n].active for n in row_objects("frame_rate"))
    assert p["window_mode_label_text"].text == "WINDOW MODE"
    names = {desktop_game.settings_screen.tabs.name_of(b) for b in _focus(desktop_game)}
    assert "window_size" in names
    assert "window_mode" in names
    assert "window_mode_check_button" not in names  # the browser's box
    assert not p["window_mode_check_button"].active
    assert not p["window_mode_row_button"].active  # no click area over the arrows
    assert p["window_mode_next_button"].active and p["window_mode_value_text"].active


def _focus(game):
    return game.settings_screen.tabs.focus_order()


def test_web_display_tab_hides_the_size_row_and_shows_a_fullscreen_toggle(web_game):
    web_game.settings_screen.open("main_menu")
    p = settings(web_game)
    assert not any(p[n].active for n in row_objects("window_size"))
    # The browser paces the frames: no Frame rate row; Show FPS stays.
    assert not any(p[n].active for n in row_objects("frame_rate"))
    assert p["show_fps_check_button"].active
    assert p["window_mode_label_text"].text == "FULLSCREEN"
    assert p["window_mode_check_button"].active and not fullscreen_checked(web_game)
    # The row's `< value >` is gone: its arrows and value are hidden for good.
    assert not any(
        p[f"window_mode_{n}"].active
        for n in ("back_button", "next_button", "value_text")
    )
    assert p["reduce_flashing_check_button"].active  # the rest is unchanged
    names = [web_game.settings_screen.tabs.name_of(b) for b in _focus(web_game)]
    assert "window_size_back_button" not in names
    assert "frame_rate_back_button" not in names
    assert names.count("show_fps_check_button") == 1
    assert names.count("window_mode_check_button") == 1  # one stop for the row
    assert not {"window_mode_back_button", "window_mode_next_button"} & set(names)


def test_clicking_the_fullscreen_toggle_asks_the_browser_and_follows_it(
    web_game, browser
):
    web_game.settings_screen.open("main_menu")
    p = settings(web_game)
    click(web_game, p["window_mode_check_button"])
    assert browser.fullscreen_requests == [True]
    settle(web_game, browser)  # the browser answers later
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()
    assert browser.document.fullscreenElement is not None
    assert fullscreen_checked(web_game)

    click(web_game, p["window_mode_label_text"])  # anywhere on the row
    assert browser.fullscreen_requests == [True, False]
    settle(web_game, browser)
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()
    assert browser.document.fullscreenElement is None
    assert not fullscreen_checked(web_game)


def test_space_after_hovering_the_fullscreen_row_asks_for_fullscreen_not_reset(
    web_game, browser, monkeypatch
):
    """The row-wide click area gives the keyboard focus to the box on a mouse
    move, so Space acts on the lit row even if the focus was on Reset."""
    web_game.settings_screen.open("main_menu")
    p = settings(web_game)
    monkeypatch.setattr(web_game, "reset_settings", lambda: pytest.fail("Reset"))
    reset = p["reset"].rect.center
    pygame.mouse.get_pos = lambda: reset
    for pos in (
        reset,
        (p["window_mode_row"].rect.left + 60, p["window_mode_row"].rect.centery),
    ):
        web_game.mouse.position = pos
        web_game.handle_event(
            pygame.event.Event(
                pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)
            )
        )
        web_game.update()
    assert web_game.settings_screen.focused_button() == "window_mode_check_button"
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        web_game.handle_event(
            pygame.event.Event(kind, key=pygame.K_SPACE, mod=0, unicode="")
        )
    assert browser.fullscreen_requests == [True]
    assert fullscreen_checked(web_game)


def test_a_refused_fullscreen_request_ends_with_the_box_empty(web_game, browser):
    web_game.settings_screen.open("main_menu")
    p = settings(web_game)
    click(web_game, p["window_mode_check_button"])
    assert fullscreen_checked(web_game)  # the request, at once

    browser.reject()  # the browser says no
    web_game._poll_web_fullscreen()
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()

    assert browser.document.fullscreenElement is None
    assert not fullscreen_checked(web_game)


def test_the_box_follows_a_fullscreen_left_with_the_browsers_own_key(web_game, browser):
    web_game.settings_screen.open("main_menu")
    web_game.set_fullscreen()
    settle(web_game, browser)
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()
    assert fullscreen_checked(web_game)
    browser.leave_fullscreen()  # Esc in the browser
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()
    assert not fullscreen_checked(web_game)


def test_f11_asks_the_browser_for_fullscreen_and_back(web_game, browser):
    assert web_game.window_mode == "windowed"
    key(web_game, pygame.K_F11)
    assert browser.fullscreen_requests == [True]
    assert web_game.window_mode == "fullscreen"  # the request, before the answer
    settle(web_game, browser)
    key(web_game, pygame.K_F11)
    assert browser.fullscreen_requests == [True, False]
    settle(web_game, browser)
    assert web_game.window_mode == "windowed"


def test_f11_on_desktop_still_cycles_the_window_mode(desktop_game, monkeypatch):
    steps = []
    monkeypatch.setattr(
        Application, "cycle_window_mode", lambda self, step=1: steps.append(step)
    )
    key(desktop_game, pygame.K_F11)
    assert steps == [1]


def test_the_fullscreen_caption_follows_the_language(web_game):
    web_game.settings_screen.open("main_menu")
    web_game.set_language("tr")
    assert settings(web_game)["window_mode_label_text"].text == "TAM EKRAN"
    assert not fullscreen_checked(web_game)  # a box has no text to translate


def test_reset_leaves_the_browsers_fullscreen(web_game, browser):
    web_game.settings_screen.open("main_menu")
    web_game.set_fullscreen()
    settle(web_game, browser)
    web_game.settings_screen._refresh_window_mode_label()
    assert fullscreen_checked(web_game)
    web_game.reset_settings()
    assert not fullscreen_checked(web_game)
    settle(web_game, browser)
    assert not web.is_fullscreen()


def test_reset_wins_over_a_fullscreen_request_that_is_still_pending(web_game, browser):
    web_game.settings_screen.open("main_menu")
    web_game.set_fullscreen()  # the browser has not answered yet
    web_game.reset_settings()  # the engine drops this one: a request is pending
    assert browser.fullscreen_requests == [True]

    settle(web_game, browser)  # the browser enters fullscreen
    web_game.update()  # Reset's wish is asked again now
    assert browser.fullscreen_requests == [True, False]
    settle(web_game, browser)
    for _ in range(FULLSCREEN_POLL_FRAMES):
        web_game.update()

    assert not web.is_fullscreen()
    assert web_game.window_mode == "windowed"
    assert not fullscreen_checked(web_game)
    web_game.update()
    assert browser.fullscreen_requests == [True, False]  # asked once, then done


def test_reset_after_a_refused_request_stays_windowed(web_game, browser):
    web_game.set_fullscreen()
    web_game.reset_settings()
    browser.reject()
    web_game._poll_web_fullscreen()
    web_game.update()
    assert not web.is_fullscreen()
    assert browser.fullscreen_requests == [True]  # nothing to leave


# -- saves ----------------------------------------------------------------------


def test_blocked_storage_loads_the_defaults(monkeypatch, tmp_path, fake_ticks, browser):
    browser.localStorage = BlockedStorage()
    game = make_game(monkeypatch, tmp_path)
    assert game.toggles == game._default_toggles
    assert game.audio.master_volume() == game._default_audio_settings["master_volume"]
    assert not game._has_saved_game()
    game.save_settings()  # a refused write must not crash either


def test_settings_persist_in_local_storage(monkeypatch, tmp_path, fake_ticks, browser):
    game = make_game(monkeypatch, tmp_path)
    game.set_toggle("reduce_flashing", True)
    game.save_settings()
    assert any(browser.localStorage.items), "nothing reached localStorage"
    again = make_game(monkeypatch, tmp_path)
    assert again.toggles["reduce_flashing"]


# -- music ----------------------------------------------------------------------


def test_the_music_is_ogg_and_no_mp3_ships(assets):
    path = Path(assets.sound_path("bg_music"))
    assert path.suffix == ".ogg"
    assert path.exists()
    assert list((Path(resource_root()) / "assets").rglob("*.mp3")) == []


# -- review follow-ups ----------------------------------------------------------


def test_the_itch_page_comes_from_settings_yaml():
    from util.config_loader import itch_page_url

    assert itch_page_url() == "https://umutcanekinci.itch.io/chokepoint"


def test_the_web_build_has_no_window_settings_to_restore_or_save(
    monkeypatch, tmp_path, fake_ticks, browser
):
    restored = []
    monkeypatch.setattr(
        Application, "restore_window_settings", lambda self, saved: restored.append(1)
    )
    game = make_game(monkeypatch, tmp_path)
    assert restored == []
    game.save_settings()
    saved = game.settings_store.load()
    assert "window_mode" not in saved and "window_size" not in saved


def test_desktop_restores_and_saves_the_window_settings(
    monkeypatch, tmp_path, fake_ticks
):
    restored = []
    monkeypatch.setattr(
        Application, "restore_window_settings", lambda self, saved: restored.append(1)
    )
    game = make_game(monkeypatch, tmp_path)
    assert restored == [1]
    game.save_settings()
    saved = game.settings_store.load()
    # An unpicked size is not saved, so the automatic size isn't frozen (pygamine #113).
    assert "window_mode" in saved and "window_size" not in saved

    game.set_resolution((1280, 720))
    game.save_settings()
    assert game.settings_store.load()["window_size"] == [1280, 720]


def test_the_web_fullscreen_label_polls_the_browser_every_few_frames(
    web_game, browser, monkeypatch
):
    web_game.settings_screen.open("main_menu")
    asked = []
    real = web.is_fullscreen
    monkeypatch.setattr(web, "is_fullscreen", lambda: asked.append(1) or real())
    frames = 2 * FULLSCREEN_POLL_FRAMES
    for _ in range(frames):
        web_game.update()
    assert len(asked) == 2  # not one JS call per frame


def test_clicking_the_toggle_refreshes_the_label_at_once(web_game, browser):
    web_game.settings_screen.open("main_menu")
    p = settings(web_game)
    click(web_game, p["window_mode_check_button"])
    assert fullscreen_checked(web_game)  # no update() in between


def test_desktop_refreshes_the_window_mode_label_every_frame(desktop_game, monkeypatch):
    desktop_game.settings_screen.open("main_menu")
    calls = []
    monkeypatch.setattr(
        desktop_game.settings_screen,
        "_refresh_window_mode_label",
        lambda: calls.append(1),
    )
    for _ in range(5):
        desktop_game.update()
    assert len(calls) == 5


def test_desktop_leaves_every_row_as_authored(desktop_game):
    desktop_game.settings_screen.open("main_menu")
    p = settings(desktop_game)
    assert all(p[n].active for n in row_objects("window_size"))
    desktop_game.settings_screen.show_tab("game")
    assert all(p[n].active for n in checkbox_row_objects("skip_intro"))
    names = {desktop_game.settings_screen.tabs.name_of(b) for b in _focus(desktop_game)}
    assert "skip_intro_check_button" in names


def test_the_web_game_tab_hides_skip_intro(web_game):
    web_game.settings_screen.open("main_menu")
    web_game.settings_screen.show_tab("game")
    p = settings(web_game)
    assert not any(p[n].active for n in checkbox_row_objects("skip_intro"))
    assert p["pause_on_focus_loss_check_button"].active
    names = {web_game.settings_screen.tabs.name_of(b) for b in _focus(web_game)}
    assert "skip_intro_check_button" not in names
    assert "pause_on_focus_loss_check_button" in names
    before = web_game.toggles["skip_intro"]
    click(web_game, p["skip_intro_check_button"])  # hidden: takes no click
    click(web_game, p["skip_intro_row_button"])
    assert web_game.toggles["skip_intro"] == before


def test_keyboard_focus_and_click_dispatch_share_the_visible_rows(web_game):
    web_game.settings_screen.open("main_menu")
    tab = web_game.settings_screen.tabs.tab("display")
    focus = {web_game.settings_screen.tabs.name_of(b) for b in _focus(web_game)}
    # One stop per row: a checkbox's box, or the row itself (a list).
    assert set(web_game.settings_screen.tabs.stop_names()) <= focus
    stops = web_game.settings_screen.tabs.stop_names()
    assert len(stops) == len(tab.visible_row_names)
    assert "window_size_next_button" not in {row.button for row in tab.visible_rows}


# ── pause on focus loss ───────────────────────────────────────────────────────


def start_battle(game):
    game.panel_manager.current_panel = "game"
    game._set_started(True)


def press_and_release(game, pos):
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))


def test_the_focus_watcher_is_installed_once_at_startup(web_game, browser):
    watchers = [script for script in browser.evals if "visibilitychange" in script]
    assert len(watchers) == 1
    assert "blur" in watchers[0]


def test_the_latch_reads_and_clears(web_game, browser):
    assert not web.take_focus_loss()

    browser.lose_focus()

    assert web.take_focus_loss()
    assert not web.take_focus_loss()


@pytest.mark.parametrize(
    "hidden, focused, expected",
    [(False, True, True), (True, True, False), (False, False, False)],
)
def test_the_page_is_focused_when_visible_and_has_the_focus(
    browser, hidden, focused, expected
):
    browser.document.hidden = hidden
    browser.document.focused = focused

    assert web.is_page_focused() is expected


def test_a_tab_switch_pauses_even_though_the_focus_is_back(web_game, browser):
    """A hidden tab runs no frames: the next update sees the page focused."""
    start_battle(web_game)

    browser.lose_focus(back=True)
    web_game.update()

    assert web_game.pause_panel.is_open
    assert not web_game._paused_by_focus_loss  # focus is back: no click to swallow
    assert not web_game.game_state.is_started


def test_switching_windows_pauses_while_still_unfocused(web_game, browser):
    start_battle(web_game)

    browser.lose_focus()
    web_game.update()

    assert web_game.pause_panel.is_open
    assert not web_game._window_focused


def test_edge_scroll_stops_while_the_page_is_unfocused(web_game, browser, monkeypatch):
    start_battle(web_game)
    web_game.set_toggle("pause_on_focus_loss", False)
    scrolled = []
    monkeypatch.setattr(
        web_game.camera, "update_with_mouse", lambda *args: scrolled.append(args)
    )
    browser.document.focused = False

    web_game.update()
    assert scrolled == []

    browser.document.focused = True
    web_game.update()
    assert len(scrolled) == 1


def test_no_pause_with_the_setting_off(web_game, browser):
    start_battle(web_game)
    web_game.set_toggle("pause_on_focus_loss", False)

    browser.lose_focus(back=True)
    web_game.update()

    assert not web_game.pause_panel.is_open
    assert web_game.game_state.is_started


def test_no_pause_in_the_menus(web_game, browser):
    browser.lose_focus(back=True)
    web_game.update()

    assert web_game.panel_manager.current_panel == "main_menu"
    assert not web_game.pause_panel.is_open


def test_no_pause_with_a_popup_open(web_game, browser):
    start_battle(web_game)
    web_game._trigger_game_over()

    browser.lose_focus(back=True)
    web_game.update()

    assert not web_game.pause_panel.is_open


def test_fullscreen_alone_does_not_pause(web_game, browser):
    """The browser's fullscreen neither hides nor blurs the page, so the latch
    stays clear (the fake mirrors that: it only sets it in lose_focus())."""
    start_battle(web_game)

    web_game.set_fullscreen()
    settle(web_game, browser)
    web_game.update()

    assert web_game.window_mode == "fullscreen"
    assert not web_game.pause_panel.is_open


def test_the_click_that_refocuses_the_page_is_swallowed(web_game, browser):
    start_battle(web_game)
    browser.lose_focus()  # switched to another window...
    web_game.update()
    browser.document.focused = True  # ...and back
    main_menu = web_game.panel_manager["game"]["pause_main_menu"]

    # The frame handles events before update(): the refocusing click comes first.
    press_and_release(web_game, main_menu.rect.center)
    web_game.update()

    assert web_game.panel_manager.current_panel == "game"
    assert web_game.pause_panel.is_open

    press_and_release(web_game, main_menu.rect.center)  # a real click

    assert web_game.panel_manager.current_panel == "main_menu"


def test_a_tab_switch_pause_leaves_no_stale_swallow(web_game, browser):
    start_battle(web_game)
    browser.lose_focus(back=True)  # tab switched away and back
    web_game.update()
    back = web_game.panel_manager["game"]["pause_back"]

    press_and_release(web_game, back.rect.center)  # the player's first click

    assert not web_game.pause_panel.is_open


def test_closing_the_pause_menu_clears_the_focus_loss_flag(web_game, browser):
    start_battle(web_game)
    browser.lose_focus()
    web_game.update()
    assert web_game._paused_by_focus_loss

    web_game._close_pause_menu()

    assert not web_game._paused_by_focus_loss


@pytest.mark.parametrize("kind", [pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED])
def test_sdl_focus_events_are_ignored_on_the_web(web_game, browser, kind):
    start_battle(web_game)
    browser.lose_focus()
    web_game.update()  # paused, the page unfocused

    web_game.handle_event(pygame.event.Event(kind))

    assert not web_game._window_focused
    assert web_game._paused_by_focus_loss
    assert web_game._swallow_press_until is None
    assert not web_game._focus_lost_pending


def test_desktop_never_asks_the_page(desktop_game, monkeypatch):
    monkeypatch.setattr(pygame.key, "get_focused", lambda: True)
    start_battle(desktop_game)

    desktop_game.update()  # would raise: there is no platform.window

    assert not desktop_game.pause_panel.is_open


def _evenly(tops, count) -> bool:
    """Whether `tops` are `count` evenly spaced rows from 0, give or take the
    pixel the scaling rounds."""
    pitch = tops[-1] / (count - 1)
    return len(tops) == count and all(
        abs(top - k * pitch) <= 1 for k, top in enumerate(tops)
    )


def _row_tops(game, rows, tab="display") -> list[int]:
    p = settings(game)
    return [p[f"{row}_row"].rect.top - p[f"{tab}_tab"].rect.top for row in rows]


def test_the_web_display_rows_close_up_over_the_hidden_ones(web_game):
    """Window size and Frame rate are hidden: the rows left start at the top of
    the tab and keep the desktop's pitch, with no gap where a hidden one was."""
    web_game.settings_screen.open("main_menu")
    visible = (
        "window_mode",
        "ui_scale",
        "show_fps",
        "reduce_flashing",
        "version_label",
    )
    pitch = _row_tops(web_game, ("frame_rate",))[0] / 3  # the hidden rows stay put
    tops = _row_tops(web_game, visible)
    assert _evenly(tops, 5) and tops[0] == 0
    assert abs(tops[1] - pitch) <= 1
    # still so after a language switch and a canvas resize rebuild the objects
    web_game.set_language("tr")
    assert _row_tops(web_game, visible) == tops
    web_game.window = pygame.Surface((1280, 720))
    web_game.set_size((1280, 720))
    web_game.on_canvas_resized((1280, 720))
    scaled = _row_tops(web_game, visible)
    assert scaled == sorted(scaled) and scaled[0] == 0
    assert len({b - a for a, b in zip(scaled, scaled[1:])}) <= 2  # rounding only


def test_the_web_game_rows_close_up_over_skip_intro(web_game):
    """Skip intro is hidden (the web has no splash): the GAME rows left start at
    the top of the tab, with no empty slot where it was."""
    web_game.settings_screen.open("main_menu")
    web_game.settings_screen.show_tab("game")
    visible = (
        "pause_on_focus_loss",
        "show_tower_ranges_while_placing",
        "hide_tower_panel_while_placing",
        "language",
    )
    tops = _row_tops(web_game, visible, "game")
    assert tops[0] == 0
    assert _evenly(tops, 4) and tops[1] > 0


def test_the_desktop_game_rows_keep_their_places(desktop_game):
    desktop_game.settings_screen.open("main_menu")
    desktop_game.settings_screen.show_tab("game")
    rows = (
        "skip_intro",
        "pause_on_focus_loss",
        "show_tower_ranges_while_placing",
        "hide_tower_panel_while_placing",
        "language",
    )
    tops = _row_tops(desktop_game, rows, "game")
    assert _evenly(tops, 5) and tops[0] == 0


def test_the_desktop_display_rows_keep_their_places(desktop_game):
    desktop_game.settings_screen.open("main_menu")
    rows = (
        "window_size",
        "window_mode",
        "ui_scale",
        "frame_rate",
        "show_fps",
        "reduce_flashing",
        "version_label",
    )
    tops = _row_tops(desktop_game, rows)
    assert _evenly(tops, 7) and tops[0] == 0


# ── the music switched off while its track is still starting (#255) ──────────


@pytest.fixture
def music_pauses(monkeypatch, web_game):
    """The pygame.mixer.music.pause() calls (the real mixer still runs), counted
    from a game that started muted: its track is not started yet."""
    web_game.audio.pause_music()
    calls: list[int] = []
    real_pause = pygame.mixer.music.pause
    monkeypatch.setattr(
        pygame.mixer.music, "pause", lambda: (calls.append(1), real_pause())[1]
    )
    return calls


def test_a_switch_off_is_repeated_on_the_web_until_the_track_has_started(
    web_game, fake_ticks, music_pauses
):
    """pygbag's pause does nothing to a track that is not playing yet, and the
    track then starts by itself: switching on and straight off again left the
    music playing with the button off."""
    web_game._toggle_music()  # on: the first switch starts the track
    web_game._toggle_music()  # off again at once
    first = len(music_pauses)

    fake_ticks["t"] += 300
    web_game.update()
    fake_ticks["t"] += 5000
    web_game.update()

    assert web_game.audio.is_music_paused
    assert len(music_pauses) > first


def test_the_repeated_pause_stops_after_its_time_and_when_music_is_on_again(
    web_game, fake_ticks, music_pauses
):
    web_game._toggle_music()
    web_game._toggle_music()
    fake_ticks["t"] += 20_000
    web_game.update()  # past its time: no more pauses
    after_time = len(music_pauses)
    fake_ticks["t"] += 1000
    web_game.update()
    assert len(music_pauses) == after_time

    web_game._toggle_music()  # on
    fake_ticks["t"] += 300
    web_game.update()

    assert not web_game.audio.is_music_paused
    assert len(music_pauses) == after_time


def test_desktop_does_not_repeat_the_pause(desktop_game, fake_ticks, monkeypatch):
    desktop_game.audio.pause_music()  # muted start
    music_pauses: list[int] = []
    real_pause = pygame.mixer.music.pause
    monkeypatch.setattr(
        pygame.mixer.music, "pause", lambda: (music_pauses.append(1), real_pause())[1]
    )
    desktop_game._toggle_music()
    desktop_game._toggle_music()
    first = len(music_pauses)

    fake_ticks["t"] += 5000
    desktop_game.update()

    assert len(music_pauses) == first
