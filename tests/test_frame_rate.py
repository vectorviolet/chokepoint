"""The DISPLAY tab's Frame rate and Show FPS settings (#118), on a real Game()
(saves in a temporary directory). The screen's refresh rate is faked: the dummy
video driver's is whatever SDL makes up."""

from functools import partial
from pathlib import Path

import pygame
import pytest

import app.game
from app.frame_rate import FRAME_RATES, NO_LIMIT, SCREEN, FrameRateOptions
from app.game import Game
from app.settings_tabs import SETTINGS_TABS
from pygamine import SaveStore
from pygamine.util.localization import localization
from ui import fps_counter
from util.config_loader import load_settings
from util.constants import TICK_MS


@pytest.fixture
def screen(monkeypatch):
    """The monitor: `screen["hz"]` is its refresh rate (None: unknown)."""
    state = {"hz": 60}
    monkeypatch.setattr(Game, "refresh_rate", lambda self: state["hz"])
    return state


@pytest.fixture
def make_game(monkeypatch, tmp_path, fake_ticks, screen):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))

    def build(saved=None):
        if saved is not None:
            SaveStore("settings", directory=tmp_path).save(saved)
        return Game()

    return build


@pytest.fixture
def game(make_game):
    return make_game()


def settings_panel(game):
    return game.panel_manager["settings"]


def value(game, name="frame_rate") -> str:
    return settings_panel(game)[f"{name}_value_text"].text


def click(game, name):
    obj = settings_panel(game)[name]
    game.mouse.position = obj.rect.center
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=obj.rect.center))


def saved(game) -> dict:
    game._save_settings()
    return game.settings_store.load()


def labels(game) -> list[str]:
    """The row's text at each entry, from the first one, by stepping `>`."""
    game._open_settings("main_menu")
    game._set_frame_rate(game._frame_rate_options.entries[0].choice)
    out = [value(game)]
    for _ in game._frame_rate_options.entries[1:]:
        click(game, "frame_rate_next_button")
        out.append(value(game))
    return out


# ── the list ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "hz, caps",
    [
        (60, [30, 60, 90, 120, 144, 165, 240, None]),
        (165, [30, 60, 90, 120, 144, 165, 240, None]),
        (75, [30, 60, 75, 90, 120, 144, 165, 240, None]),  # not in the list: added
        (360, [30, 60, 90, 120, 144, 165, 240, 360, None]),
        (None, [30, 60, 90, 120, 144, 165, 240, None]),
    ],
)
def test_the_list_is_the_fixed_rates_plus_the_screens_then_no_limit(hz, caps):
    assert [e.cap for e in FrameRateOptions(hz, 165).entries] == caps


@pytest.mark.parametrize("hz", [60, 75, 144, 360])
def test_exactly_the_screens_entry_carries_the_mark(hz):
    marked = [e for e in FrameRateOptions(hz, 165).entries if e.is_screen]
    assert [(e.cap, e.choice) for e in marked] == [(hz, SCREEN)]


def test_an_unknown_refresh_rate_has_no_marked_entry():
    options = FrameRateOptions(None, 165)
    assert not any(e.is_screen for e in options.entries)
    assert options.entry(SCREEN).cap == 165  # the default: a plain 165


def test_a_number_equal_to_the_refresh_rate_is_the_screen_entry():
    """A 144 saved on another monitor must not be a second 144 entry."""
    options = FrameRateOptions(144, 165)
    assert options.entry(144) is options.entry(SCREEN)
    assert options.normalize(144) == SCREEN
    assert [e.cap for e in options.entries].count(144) == 1
    other = FrameRateOptions(165, 165)
    assert other.entry(144).is_screen is False
    assert other.normalize(144) == 144


@pytest.mark.parametrize(
    "bad", [None, True, False, 0, -60, 61, 75, 1.5, "60", "fast", [], {}, "Screen"]
)
def test_only_real_entries_are_valid(bad):
    assert not FrameRateOptions(60, 165).is_valid(bad)


def test_the_fallback_is_one_of_the_fixed_rates():
    assert load_settings()["window"]["fps"] in FRAME_RATES


def test_the_row_cycles_every_entry_and_wraps(game, screen):
    screen["hz"] = 75
    game._open_settings("main_menu")
    assert labels(game) == [
        "30",
        "60",
        "75 (SCREEN)",
        "90",
        "120",
        "144",
        "165",
        "240",
        "NO LIMIT",
    ]
    click(game, "frame_rate_next_button")  # wraps from NO LIMIT
    assert value(game) == "30"
    click(game, "frame_rate_back_button")
    assert value(game) == "NO LIMIT"


# ── default, applying, saving, reset ─────────────────────────────────────────


def test_the_default_is_the_screens_rate_and_is_saved_as_screen(game):
    assert game.frame_rate == SCREEN
    assert game.fps_limit == 60
    game._open_settings("main_menu")
    assert value(game) == "60 (SCREEN)"
    assert saved(game)["frame_rate"] == SCREEN


def test_a_165_hz_screen_defaults_to_165(make_game, screen):
    screen["hz"] = 165
    game = make_game()
    assert game.fps_limit == 165
    assert value(game) == "165 (SCREEN)"


def test_an_unknown_refresh_rate_defaults_to_a_plain_165(make_game, screen):
    screen["hz"] = None
    game = make_game()
    assert game.fps_limit == load_settings()["window"]["fps"] == 165
    assert value(game) == "165"


def test_picking_an_entry_applies_the_cap_at_once_and_saves_it(game):
    game._open_settings("main_menu")
    click(game, "frame_rate_back_button")  # 60 -> 30
    assert (value(game), game.fps_limit, game.frame_rate) == ("30", 30, 30)
    assert saved(game)["frame_rate"] == 30
    game._set_frame_rate(NO_LIMIT)
    assert game.fps_limit is None
    assert value(game) == "NO LIMIT"
    assert saved(game)["frame_rate"] == NO_LIMIT


def test_the_choice_survives_a_restart(make_game):
    first = make_game()
    first._set_frame_rate(120)
    first._save_settings()
    second = make_game()
    assert (second.frame_rate, second.fps_limit) == (120, 120)
    first._set_frame_rate(SCREEN)
    first._save_settings()
    assert make_game().frame_rate == SCREEN


def test_the_engine_is_capped_at_startup(make_game):
    """The cap is applied before the first frame (the splash runs with it)."""
    assert make_game({"frame_rate": 90}).fps_limit == 90


@pytest.mark.parametrize(
    "settings",
    [
        {},  # an old settings file without the key
        {"frame_rate": None},
        {"frame_rate": "fast"},
        {"frame_rate": 61},
        {"frame_rate": 0},
        {"frame_rate": True},
        {"frame_rate": [60]},
    ],
)
def test_a_missing_or_invalid_value_loads_the_default(make_game, settings):
    game = make_game(settings)
    assert game.frame_rate == SCREEN
    assert game.fps_limit == 60


def test_a_saved_number_equal_to_this_screens_rate_follows_the_screen(
    make_game, screen
):
    """The 144 was picked as a plain cap on a 165 Hz monitor; on a 144 Hz one it
    is the screen entry (one entry, no duplicate), saved as "screen" from now on."""
    screen["hz"] = 144
    game = make_game({"frame_rate": 144})
    assert game.frame_rate == SCREEN
    assert saved(game)["frame_rate"] == SCREEN
    assert value(game) == "144 (SCREEN)"


def test_reset_to_default_restores_the_screen_entry(game):
    game._open_settings("main_menu")
    game._set_frame_rate(NO_LIMIT)
    click(game, "reset")
    assert (game.frame_rate, game.fps_limit) == (SCREEN, 60)
    assert value(game) == "60 (SCREEN)"
    assert saved(game)["frame_rate"] == SCREEN


def test_the_refresh_rate_is_read_again_on_a_window_mode_change(game, screen):
    assert game.fps_limit == 60
    screen["hz"] = 144  # the window went to another monitor
    game.on_canvas_resized(
        game.size
    )  # the engine calls it after every window mode change
    assert game.fps_limit == 144
    assert game.frame_rate == SCREEN


def test_the_refresh_rate_is_read_again_when_settings_opens(game, screen):
    screen["hz"] = 120
    game._open_settings("main_menu")
    assert game.fps_limit == 120
    assert value(game) == "120 (SCREEN)"


def test_a_plain_cap_stays_when_the_screen_changes(game, screen):
    game._set_frame_rate(90)
    screen["hz"] = 144
    game._open_settings("main_menu")
    assert (game.frame_rate, game.fps_limit) == (90, 90)
    assert value(game) == "90"


def test_the_marked_entry_follows_a_language_switch(game):
    game._open_settings("main_menu")
    game.set_language("tr")
    assert value(game) == "60 (EKRAN)"
    game._set_frame_rate(NO_LIMIT)
    game.set_language("tr")
    assert value(game) == "SINIRSIZ"
    game.set_language("en")
    assert value(game) == "NO LIMIT"
    assert localization.language == "en"


def test_the_word_vsync_appears_nowhere_in_the_players_texts():
    config = Path(__file__).resolve().parent.parent / "config"
    for path in (*(config / "lang").glob("*.yaml"), config / "panels.yaml"):
        assert "vsync" not in path.read_text("utf-8").lower(), path.name


def test_the_game_never_asks_for_vsync(game, monkeypatch):
    monkeypatch.setattr(
        Game, "set_vsync", lambda self, enabled: pytest.fail("set_vsync() called")
    )
    game._open_settings("main_menu")
    for _ in range(3):
        click(game, "frame_rate_next_button")
    game.on_canvas_resized(
        game.size
    )  # the engine calls it after every window mode change


# ── keyboard order ───────────────────────────────────────────────────────────


def test_the_keyboard_visits_the_display_rows_top_to_bottom(game):
    game._open_settings("main_menu")
    names = [game.settings_tabs.name_of(b) for b in game.settings_tabs.focus_order()]
    rows = [
        "window_size",
        "window_mode",
        "frame_rate",
        "show_fps",
        "reduce_flashing",
        "version_label",
    ]
    assert [n for n in names if n.endswith("_back_button") and n[:-12] in rows] == [
        f"{row}_back_button" for row in rows
    ]
    panel = settings_panel(game)
    tops = [panel[f"{row}_back_button"].rect.top for row in rows]
    assert tops == sorted(tops)  # the order on screen is the order of the focus


def test_the_display_tab_lists_both_new_rows(game):
    display = next(t for t in SETTINGS_TABS if t.key == "display")
    buttons = [row.button for row in display.rows]
    assert "frame_rate_next_button" in buttons and "show_fps_next_button" in buttons


# ── the simulation keeps its tick ────────────────────────────────────────────


def _run_battle(game, fake_ticks, cap):
    """Plays 8 s of a started battle at the frame rate `cap` allows (a no-limit
    machine renders 500 frames a second here)."""
    game._start_new_game()
    game.game_state.is_started = True
    fake_ticks["t"] = 0
    game.update()  # primes the frame clock
    frame_ms = 1000 / (cap or 500)
    for _ in range(round(8000 / frame_ms)):
        fake_ticks["t"] += frame_ms
        game.update()
    gs = game.game_state
    return (
        gs.level,
        gs.lives,
        gs.money,
        round(gs.time_ms / TICK_MS),
        sorted((round(e.position.x), round(e.position.y)) for e in game.enemies),
    )


def test_the_game_speed_is_the_same_at_30_60_and_no_limit(make_game, fake_ticks):
    results = []
    for choice in (30, 60, NO_LIMIT):
        game = make_game()
        game._set_frame_rate(choice)
        results.append(_run_battle(game, fake_ticks, game.fps_limit))
    assert results[0][4], "no enemies on the path to compare"
    ticks = [r[3] for r in results]
    assert max(ticks) - min(ticks) <= 1  # a frame's rounding at most
    assert results[0][:3] == results[1][:3] == results[2][:3]
    for other in results[1:]:  # a tick's worth of rounding at most
        for (x, y), (ox, oy) in zip(results[0][4], other[4], strict=True):
            assert abs(x - ox) <= 2 and abs(y - oy) <= 2


# ── Show FPS ─────────────────────────────────────────────────────────────────


def test_show_fps_defaults_off_toggles_saves_and_resets(make_game):
    game = make_game()
    game._open_settings("main_menu")
    assert game.toggles["show_fps"] is False
    assert value(game, "show_fps") == "OFF"
    click(game, "show_fps_next_button")
    assert (game.toggles["show_fps"], value(game, "show_fps")) == (True, "ON")
    assert saved(game)["show_fps"] is True
    assert make_game().toggles["show_fps"] is True
    click(game, "show_fps_back_button")
    assert game.toggles["show_fps"] is False
    game.set_toggle("show_fps", True)
    click(game, "reset")
    assert game.toggles["show_fps"] is False
    assert saved(game)["show_fps"] is False


def test_show_fps_off_for_an_old_settings_file(make_game):
    assert make_game({"language": "en"}).toggles["show_fps"] is False


def test_the_counter_shows_the_measured_rate_a_few_times_a_second(game):
    counter = game.fps_counter
    counter.update(16, 143.6)
    assert counter.text == "144 FPS"
    counter.update(16, 60.0)  # too soon to sample again
    assert counter.text == "144 FPS"
    counter.update(fps_counter.REFRESH_MS, 60.0)
    assert counter.text == "60 FPS"


def test_the_counter_says_so_before_the_first_measurement(game):
    game.fps_counter.update(16, None)
    assert game.fps_counter.text == "-- FPS"


def test_the_counter_renders_its_text_only_when_the_number_changes(game, monkeypatch):
    renders = []
    real = fps_counter.render_outlined_label
    monkeypatch.setattr(
        fps_counter,
        "render_outlined_label",
        lambda *args: renders.append(args[1]) or real(*args),
    )
    counter = game.fps_counter
    for _ in range(10):
        counter.update(fps_counter.REFRESH_MS, 60.0)
    counter.update(fps_counter.REFRESH_MS, 61.0)
    assert renders == ["60 FPS", "61 FPS"]


def test_update_reads_the_engines_measured_rate_while_shown(game, monkeypatch):
    monkeypatch.setattr(Game, "fps", property(lambda self: 99.4))
    game.update()
    assert game.fps_counter.text == ""  # off: nothing sampled
    game.set_toggle("show_fps", True)
    game.update()
    assert game.fps_counter.text == "99 FPS"
    game.set_toggle("show_fps", False)
    game.update()
    assert game.fps_counter.text == ""  # starts fresh when shown again


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("panel", ["main_menu", "play_menu", "credits", "settings"])
def test_in_the_menus_the_counter_sits_in_the_top_right_corner(game, panel, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)
    game.set_toggle("show_fps", True)
    game.panel_manager.current_panel = panel
    game.update()
    rect = game.fps_counter.rect(size[0] - fps_counter.MARGIN)
    assert rect.right == size[0] - fps_counter.MARGIN
    assert rect.top == fps_counter.MARGIN
    # nothing of the panel is in that corner
    panel_objects = game.panel_manager[panel].values()
    for obj in panel_objects:
        if (
            getattr(obj, "active", True)
            and hasattr(obj, "draw")
            and hasattr(obj, "rect")
        ):
            r = obj.rect
            if r.width < size[0] // 2:  # not a full-window background
                assert not rect.colliderect(r), (panel, obj)


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("language", ["en", "tr"])
def test_in_a_battle_the_counter_covers_no_hud_object(game, size, language):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)
    game.set_language(language)
    game._start_new_game()
    game.set_toggle("show_fps", True)
    game.update()
    panel = game.panel_manager["game"]
    right = panel["control_panel_bg"].rect.left - fps_counter.MARGIN
    rect = game.fps_counter.rect(right)
    assert rect.left >= 0 and rect.top >= 0
    popups = game._popup_object_ids
    for name, obj in panel.items():
        if id(obj) in popups or not getattr(obj, "active", True):
            continue
        if hasattr(obj, "draw") and hasattr(obj, "rect"):
            assert not rect.colliderect(obj.rect), name


def test_the_counter_is_drawn_over_the_hud_and_under_the_popups(game, monkeypatch):
    game._start_new_game()
    game.set_toggle("show_fps", True)
    game._open_pause_menu()
    game.update()
    order = []
    panel = game.panel_manager["game"]
    monkeypatch.setattr(game, "_draw_kill_coins", lambda: order.append("hud"))
    monkeypatch.setattr(game, "_draw_fps_counter", lambda canvas: order.append("fps"))
    monkeypatch.setattr(
        panel["pause_panel_bg"], "draw", lambda surface: order.append("popup")
    )
    game._draw_game_panel(game.window)
    assert order == ["hud", "fps", "popup"]


def test_the_counter_steps_aside_for_the_f1_panel(game):
    """F1's panel (top-right, shows the rate itself) is drawn over that corner."""
    game._start_new_game()
    game._is_in_debug_mode = True
    game.set_toggle("show_fps", False)
    game.update()
    game.draw()
    without = pygame.image.tobytes(game.window, "RGB")
    game.set_toggle("show_fps", True)
    game.update()
    game.draw()
    assert pygame.image.tobytes(game.window, "RGB") == without
