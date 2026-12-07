"""The UI scale setting (#134): Settings > DISPLAY > UI scale, 80 / 90 / 100 / 110
/ 125 %, where 100% is 80% of the authored layout (so 125% is exactly the old size).
Checked on a real Game (saves in a temporary folder), which is re-scaled in place
to every step where a test needs them all."""

from functools import partial

import pygame
import pytest

import app.game
import app.settings_tabs
from app import ui_steps
from app.game import CORNER_ANCHOR, CORNER_PANELS, Game
from gameplay.combat.tower_placement import SHORTCUT_RADIUS
from pygamine import SaveStore
from pygamine.util.localization import localization
from ui.hud_slide import BUY_BUTTONS

SIZES = [(1920, 1080), (1280, 720), (1280, 1024)]  # the last is not 16:9


@pytest.fixture
def make_game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))

    def build(saved=None):
        if saved is not None:
            SaveStore("settings", directory=tmp_path).save(saved)
        return Game()

    return build


@pytest.fixture
def game(make_game):
    return make_game()


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def click(game, pos):
    game.mouse.position = pos
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))


def settings(game):
    return game.panel_manager["settings"]


# -- the steps and the scale they mean -------------------------------------------


def test_the_steps_are_relative_to_a_default_that_is_80_percent_of_the_layout():
    assert ui_steps.STEPS == (80, 90, 100, 110, 125)
    assert ui_steps.DEFAULT == 100
    assert ui_steps.factor(100) == pytest.approx(0.8)
    assert ui_steps.factor(125) == 1.0  # exactly the old size
    assert ui_steps.factor(80) == pytest.approx(0.64)


@pytest.mark.parametrize("value", [None, True, 0, 95, 100.0, "100", [100], -100])
def test_an_invalid_step_is_refused(value):
    assert not ui_steps.is_valid(value)


def test_cycling_wraps_at_both_ends():
    assert ui_steps.cycle(125, 1) == 80 and ui_steps.cycle(80, -1) == 125
    assert ui_steps.cycle(100, 1) == 110 and ui_steps.cycle(100, -1) == 90


def test_padding_scales_like_everything_else():
    assert ui_steps.scale_padding(10, 0.5) == 5
    assert ui_steps.scale_padding([5, 10, 5, 50], 0.64) == [3, 6, 3, 32]


@pytest.mark.parametrize("size", SIZES)
def test_the_scale_is_the_fit_times_the_step(game, size):
    resize(game, size)
    fit = min(1.0, size[0] / 1920, size[1] / 1080)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        assert game.ui_scale == pytest.approx(fit * step * 0.8 / 100), (size, step)
        assert game.version_label.ui_scale == game.ui_scale
        assert game.fps_counter.ui_scale == game.ui_scale
        assert game.spend_feedback.ui_scale == game.ui_scale


def test_a_tiny_canvas_gets_the_smallest_scale_not_a_crash(game):
    resize(game, (640, 360))
    game._set_ui_scale(80)
    assert game.ui_scale == ui_steps.MIN_SCALE


# -- the setting: default, save, load, reset, live change --------------------------


def test_the_default_is_100_and_shown_on_the_row(game):
    assert game.ui_scale_step == 100
    assert settings(game)["ui_scale_value_text"].text == "100%"


def test_a_saved_step_is_loaded(make_game):
    game = make_game({"ui_scale": 125})
    fit = min(1.0, game.size[0] / 1920, game.size[1] / 1080)
    assert game.ui_scale_step == 125 and game.ui_scale == pytest.approx(fit)
    assert settings(game)["ui_scale_value_text"].text == "125%"


@pytest.mark.parametrize("bad", [None, 95, "big", True, 100.5, [1], 0])
def test_a_missing_or_invalid_saved_step_loads_100(make_game, bad):
    game = make_game({"ui_scale": bad})
    assert game.ui_scale_step == 100
    game = make_game({})
    assert game.ui_scale_step == 100


def test_leaving_settings_saves_the_step(game, tmp_path):
    game._open_settings("main_menu")
    game._cycle_ui_scale(1)
    game._leave_settings()
    assert SaveStore("settings", directory=tmp_path).load()["ui_scale"] == 110


def test_reset_returns_to_100(game, tmp_path):
    game._open_settings("main_menu")
    game._set_ui_scale(80)
    game._reset_settings()
    assert game.ui_scale_step == 100
    assert game.ui_scale == pytest.approx(0.8 * game.size[0] / 1920)
    assert settings(game)["ui_scale_value_text"].text == "100%"
    assert SaveStore("settings", directory=tmp_path).load()["ui_scale"] == 100


def test_the_row_cycles_live_and_wraps(game):
    game._open_settings("main_menu")
    shown = []
    for _ in range(len(ui_steps.STEPS) + 1):
        game._cycle_ui_scale(1)
        shown.append(settings(game)["ui_scale_value_text"].text)
    assert shown == ["110%", "125%", "80%", "90%", "100%", "110%"]  # wrapped
    game._cycle_ui_scale(-1)
    assert settings(game)["ui_scale_value_text"].text == "100%"


def test_the_row_is_on_the_web_too(make_game, browser):
    game = make_game()
    names = {
        name
        for tab in app.settings_tabs.SETTINGS_TABS
        for name in tab.visible_row_names
    }
    assert "ui_scale" in names
    assert settings(game)["ui_scale_row"].active


# -- a live change keeps the page, the tab, the focus and the run -------------------


def test_a_live_change_keeps_the_tab_and_the_keyboard_focus(game):
    game._open_settings("main_menu")
    game._show_settings_tab("display")
    ui_next = settings(game)["ui_scale_next_button"]
    game._build_settings_controller(ui_next)
    game._set_ui_scale(80)
    assert game.panel_manager.current_panel == "settings"
    assert game.settings_tabs.active == "display"
    assert game._focused_settings_button() == "ui_scale_next_button"


def test_a_live_change_from_the_pause_menu_keeps_the_paused_run(game):
    game._start_new_game()
    game._set_started(True)
    money, level = game.game_state.money, game.game_state.level
    game._open_pause_menu()
    game._open_settings("game")
    game._set_ui_scale(110)
    assert not game.game_state.is_started
    assert game.pause_panel.is_open and game._resume_on_unpause
    assert (game.game_state.money, game.game_state.level) == (money, level)
    game._leave_settings()
    assert game.panel_manager.current_panel == "game"
    game._close_pause_menu()
    assert game.game_state.is_started  # the run resumes as it was


def test_the_selected_tower_panel_survives_a_change(game):
    game._start_new_game()
    game.panel_manager.current_panel = "game"
    game.game_state.money = 10_000
    game.tower_controller.buying_tower_type = 1
    row, col = next(
        (r, c)
        for r, cells in enumerate(game.tilemap.buildable_grid)
        for c, ok in enumerate(cells)
        if ok
    )
    from gameplay.towers import TowerFactory

    tower = TowerFactory.create(
        1, row, col, game.tower_config, game.assets, game.audio, game.tilemap.map_width
    )
    game.towers.append(tower)
    game.game_state.selected_tower = tower
    game.tower_info.show(tower)
    game._set_ui_scale(80)
    assert game.tower_info.is_open
    assert game.panel_manager["game"]["tower_info_bg"].active


# -- the mouse: clicks land on what is drawn, also while the layout moves ----------


def test_cycling_with_the_mouse_works_repeatedly_and_hits_what_is_drawn(game):
    game._open_settings("main_menu")
    seen = []
    for _ in range(2 * len(ui_steps.STEPS)):
        button = settings(game)["ui_scale_next_button"]
        before = game.ui_scale_step
        click(game, button.rect.center)  # where the `>` is drawn right now
        assert game.ui_scale_step == ui_steps.cycle(before, 1)
        seen.append(button.rect.center)
        # The frame after, the row under the cursor is the drawn one again.
        game.update()
    assert len(set(seen)) > 1  # the button did move under the cursor
    # Back, at its drawn place, still leaves Settings after the last change.
    click(game, settings(game)["back"].rect.center)
    assert game.panel_manager.current_panel == "main_menu"


def test_a_click_on_the_old_place_hits_the_new_layout_not_a_stale_object(game):
    game._open_settings("main_menu")
    old = settings(game)["ui_scale_next_button"].rect.center
    game._set_ui_scale(125)
    controls = {
        name: obj.rect
        for name, obj in settings(game).items()
        if name.endswith("_button") and obj.active
    }
    hit = [name for name, rect in controls.items() if rect.collidepoint(old)]
    before = game.ui_scale_step
    click(game, old)
    if not hit:  # nothing is drawn there now: the click does nothing
        assert game.ui_scale_step == before


@pytest.mark.parametrize("size", SIZES)
def test_the_menu_buttons_work_where_they_are_drawn_at_every_step(game, size):
    resize(game, size)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        game.panel_manager.current_panel = "main_menu"
        for name, panel_name in (("credits", "credits"), ("settings", "settings")):
            rect = game.panel_manager["main_menu"][name].rect
            assert pygame.Rect((0, 0), size).contains(rect), (name, step)
            click(game, rect.center)
            assert game.panel_manager.current_panel == panel_name, (name, step)
            game.panel_manager.current_panel = "main_menu"


@pytest.mark.parametrize("size", SIZES)
def test_the_music_button_works_where_it_is_drawn_at_every_step(game, size):
    resize(game, size)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        for panel_name in ("main_menu", "play_menu", "credits", "settings"):
            game.panel_manager.current_panel = panel_name
            button = game.panel_manager[panel_name]["music_toggle_button"]
            paused = game.audio.is_music_paused
            click(game, button.rect.center)
            assert game.audio.is_music_paused != paused, (panel_name, step)
            click(game, button.rect.center)


# -- the corner objects keep to the corner ----------------------------------------


@pytest.mark.parametrize("size", SIZES)
def test_the_corner_objects_keep_their_inset_scaled_at_every_step(game, size):
    resize(game, size)
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        s = game.ui_scale
        for panel_name in ("main_menu", "play_menu", "credits", "settings"):
            rect = game.panel_manager[panel_name]["music_toggle_button"].rect
            assert (rect.left, rect.top) == (round(25 * s), round(25 * s)), (
                panel_name,
                step,
                size,
            )
        game_panel = game.panel_manager["game"]
        for name, y in (
            ("level_text", 15),
            ("live_text", 75),
            ("coin_text", 135),
            ("tower_info_bg", 205),
        ):
            rect = game_panel[name].rect
            assert (rect.left, rect.top) == (round(15 * s), round(y * s)), (
                name,
                step,
                size,
            )


def test_every_corner_anchor_is_a_point_that_takes_no_click(game):
    for name in CORNER_PANELS:
        anchor = game.panel_manager[name][CORNER_ANCHOR]
        assert anchor.rect.topleft == (0, 0) and anchor.rect.size == (0, 0)
        assert not anchor.rect.collidepoint((0, 0))


# -- the buy bar, the number badges and the tooltip -------------------------------


@pytest.mark.parametrize("language", ["en", "tr"])
@pytest.mark.parametrize("size", SIZES)
def test_prices_and_badges_stay_in_and_on_the_buy_bar_at_every_step(
    game, language, size
):
    resize(game, size)
    game.set_language(language)
    game._start_new_game()
    game.game_state.money = 99_999
    game.hud.refresh()
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        panel = game.panel_manager["game"]
        bar = panel["tower_panel_bg"].rect
        for i in range(4):
            fee = panel[f"fee_text_{i + 1}"].rect
            button = panel[BUY_BUTTONS[i]].rect
            assert bar.contains(fee), (i, step, size, fee, bar)
            assert bar.contains(button), (i, step, size)
            assert fee.top >= button.bottom - 2, (i, step)  # under its button
        radius = max(1, round(SHORTCUT_RADIUS * game.ui_scale))
        assert game.tower_controller._shortcut_radius == radius
        # The badges are over the HUD bar's edge by the overhang the slide uses.
        assert game.hud_slide.groups["tower_bar"].margin == round(8 * game.ui_scale)


def test_the_buy_bar_slides_fully_off_screen_at_every_step(game):
    game._start_new_game()
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        group = game.hud_slide.groups["tower_bar"]
        group.hidden = 1.0
        dy = group.offset()[1]
        top = min(obj.rect.top for obj in group.objects)
        overhang = round(8 * game.ui_scale)
        assert top - overhang + dy >= game.size[1], step


def test_the_counter_texts_have_scaled_padding(game):
    game._start_new_game()
    game._set_ui_scale(80)
    s = game.ui_scale
    live = game.panel_manager["game"]["live_text"]
    assert live.padding == tuple(round(v * s) for v in (5, 10, 5, 50))
    image = game.panel_manager["game"]["live_image"].rect
    assert live.rect.contains(image)
    assert (
        image.right <= live.rect.left + live.padding[3] + 1
    )  # the icon fits in the padding


@pytest.mark.parametrize("size", SIZES)
def test_the_spend_text_follows_the_counter(game, size):
    resize(game, size)
    heights = []
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        game.spend_feedback.add_spend(100)
        heights.append(game.spend_feedback.texts[-1].label.get_height())
        game.spend_feedback.clear()
    assert heights == sorted(heights) and heights[0] < heights[-1]


def test_the_tooltip_gap_follows_the_scale(game):
    game._start_new_game()
    gaps = []
    for step in (80, 125):
        game._set_ui_scale(step)
        game.buy_tooltip.show(None)
        game.buy_tooltip.show(2)
        panel = game.panel_manager["game"]
        gaps.append(
            panel["tower_panel_bg"].rect.top - panel["buy_tooltip_bg"].rect.bottom
        )
    assert gaps[0] < gaps[1]


def test_the_credits_back_is_the_size_of_settings_back(game):
    for step in ui_steps.STEPS:
        game._set_ui_scale(step)
        credits_back = game.panel_manager["credits"]["back"].rect
        settings_back = settings(game)["back"].rect
        assert credits_back.size == settings_back.size, step
        assert (
            game.panel_manager["credits"]["back_text"].font.get_height()
            == settings(game)["back_text"].font.get_height()
        )
        play = game.panel_manager["play_menu"]
        assert (
            play["back"].rect.size
            == play["new_game"].rect.size
            == play["continue_game"].rect.size
        )


def test_localization_is_untouched_by_a_rescale(game):
    game.set_language("tr")
    game._set_ui_scale(80)
    assert localization.language == "tr"
