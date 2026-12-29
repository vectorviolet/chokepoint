"""The HUD buttons' tooltips (#130): the control panel's (ui/hud_tooltips.py)
and the keycap on the towers' (ui/buy_tooltip.py)."""

from functools import partial
from pathlib import Path

import pygame
import pytest
import yaml
from pygamine import SaveStore
from pygamine.ui_widgets.tooltip import DEFAULT_DELAY_MS, TooltipManager

import app.game
from app.game import Game
from app.key_bindings import TOWER_ACTIONS
from app.key_caps import cap_for
from ui.hud_slide import BUY_BUTTONS
from ui.hud_tooltips import BUTTONS

ACTIONS = {
    "menu_button": "pause_menu",
    "start_pause_button": "start_pause",
    "auto_pause_button": "pause_after_round",
    "keep_placing_button": "keep_placing",
    "speed_toggle_button": "game_speed",
    "repair_all_button": "repair_all",
}


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    mouse = {"pos": (0, 0)}
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: mouse["pos"])
    # The dummy driver's window never has the pointer.
    monkeypatch.setattr(TooltipManager, "mouse_focused", staticmethod(lambda: True))
    g = Game()
    g._start_new_game()
    g.test_mouse = mouse
    g.test_ticks = fake_ticks
    return g


def panel(game):
    return game.panel_manager["game"]


def center(game, name):
    return panel(game)[name].rect.center


def frame(game, ms=0):
    game.test_ticks["t"] += ms
    game.update()


def hover(game, name, ms=DEFAULT_DELAY_MS):
    """Rests the pointer on the button `name` for `ms`."""
    game.test_mouse["pos"] = center(game, name)
    frame(game)
    frame(game, ms)


def press(game, key):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0))
    frame(game)


def click(game, name):
    pos = center(game, name)
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=pos))
    frame(game)


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def shown(game):
    return game.hud_tooltips.current


def tip(game):
    return game.hud_tooltips.tooltips[shown(game)]


def keycap(game, name):
    return game.hud_tooltips.tooltips[name].key_icon


def test_every_button_on_the_control_panel_has_a_tooltip_with_a_key():
    path = Path(__file__).resolve().parent.parent / "config" / "panels.yaml"
    panels = yaml.safe_load(path.read_text(encoding="utf-8"))
    buttons = panels["panels"]["game"]["objects"]["button_panel"]["objects"]
    assert list(BUTTONS) == list(buttons) == list(ACTIONS)


@pytest.mark.parametrize("name", BUTTONS)
def test_resting_on_a_button_shows_its_name_and_keycap(game, name):
    hover(game, name)
    assert shown(game) == name
    assert tip(game).action == ACTIONS[name]
    assert tip(game).text
    assert tip(game).key_label is None and tip(game).key_icon is not None
    game.draw()


def test_it_waits_the_delay(game):
    hover(game, "keep_placing_button", DEFAULT_DELAY_MS - 1)
    assert shown(game) is None
    frame(game, 1)
    assert shown(game) == "keep_placing_button"


def test_moving_off_hides_it_and_the_delay_starts_again(game):
    hover(game, "keep_placing_button")
    game.test_mouse["pos"] = (0, 0)
    frame(game)
    assert shown(game) is None
    hover(game, "keep_placing_button", DEFAULT_DELAY_MS - 1)
    assert shown(game) is None


@pytest.mark.parametrize(
    "language, speed, hourglass",
    [
        ("en", "GAME SPEED", "PAUSE AFTER ROUND"),
        ("tr", "OYUN HIZI", "TUR SONUNDA DURAKLAT"),
    ],
)
def test_the_speed_and_hourglass_tooltips_name_their_buttons(
    game, language, speed, hourglass
):
    game.set_language(language)
    for name, text in (
        ("speed_toggle_button", speed),
        ("auto_pause_button", hourglass),
    ):
        hover(game, name)
        assert tip(game).text == text


def test_start_and_pause_follow_the_run(game):
    hover(game, "start_pause_button")
    assert tip(game).text == "START"
    press(game, pygame.K_SPACE)  # still hovering
    assert game.game_state.is_started
    assert tip(game).text == "PAUSE"
    press(game, pygame.K_SPACE)
    assert tip(game).text == "START"


def test_a_click_hides_it_until_the_pointer_leaves(game):
    hover(game, "keep_placing_button")
    click(game, "keep_placing_button")
    assert game.keep_placing  # the tooltip took nothing from the click
    frame(game, DEFAULT_DELAY_MS * 2)
    assert shown(game) is None


@pytest.mark.parametrize("name", ["repair_all_button"])
def test_a_grayed_button_still_has_its_tooltip(game, name):
    game.game_state.money = 0
    game.hud.refresh()
    hover(game, name)
    assert panel(game)[name].state == "disabled"
    assert shown(game) == name


def test_a_rebind_shows_at_once(game):
    hover(game, "keep_placing_button")
    before = tip(game)._surface
    assert game.key_bindings.rebind("keep_placing", pygame.K_k) is None
    assert tip(game)._surface is not before
    drawn = keycap(game, "keep_placing_button")
    expected = tip(game)._keycaps.render(cap_for(pygame.K_k, locked=False))
    assert drawn is expected


def test_the_name_follows_the_language(game):
    hover(game, "start_pause_button")
    game.set_language("tr")
    assert tip(game).text == "BAŞLAT"


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_a_popup_hides_it(game, popup):
    hover(game, "keep_placing_button")
    getattr(game, popup).open()
    frame(game)
    assert shown(game) is None
    getattr(game, popup).close()
    frame(game)
    assert shown(game) is None  # the delay again


def test_sliding_the_hud_away_hides_it(game):
    hover(game, "keep_placing_button")
    game.hud_slide.toggle()
    frame(game)
    assert shown(game) is None
    frame(game, 1000)
    frame(game, DEFAULT_DELAY_MS)
    assert shown(game) is None


def test_placing_a_tower_hides_it_with_the_control_panel(game):
    hover(game, "keep_placing_button")
    press(game, pygame.K_1)
    assert game.tower_controller.is_construct_mode()
    assert shown(game) is None


def test_leaving_the_page_forgets_the_hover(game):
    hover(game, "keep_placing_button")
    game.panel_manager.current_panel = "main_menu"
    frame(game)
    assert shown(game) is None
    game.panel_manager.current_panel = "game"
    frame(game)
    assert shown(game) is None


def test_it_is_not_part_of_the_hud(game):
    hover(game, "keep_placing_button")
    rect = tip(game).rect
    assert not game.tower_controller.is_over_ui(rect.center)


@pytest.mark.parametrize("change", ["resize", "ui_scale"])
def test_a_panel_rebuild_leaves_no_old_tooltip(game, change):
    hover(game, "keep_placing_button")
    old = list(game.hud_tooltips.tooltips.values())
    if change == "resize":
        resize(game, (1280, 720))
    else:
        game._set_ui_scale(125)
    assert shown(game) is None
    assert not any(t.shown for t in old)
    # The old ones no longer listen: a rebind renders nothing for them.
    surfaces = [t._surface for t in old]
    game.key_bindings.rebind("keep_placing", pygame.K_k)
    assert [t._surface for t in old] == surfaces
    hover(game, "keep_placing_button")
    assert shown(game) == "keep_placing_button"


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("language", ["en", "tr"])
@pytest.mark.parametrize("step", [80, 125])
def test_every_tooltip_stays_on_screen_and_off_its_button(game, size, language, step):
    resize(game, size)
    game.set_language(language)
    game._set_ui_scale(step)
    screen = pygame.Rect((0, 0), size)
    for name in BUTTONS:
        game.test_mouse["pos"] = (0, 0)
        frame(game)
        hover(game, name)
        rect = tip(game).rect
        assert screen.contains(rect), name
        assert not rect.colliderect(panel(game)[name].rect), name
        assert rect.right <= panel(game)["control_panel_bg"].rect.left, name
    for number, button in enumerate(BUY_BUTTONS, start=1):
        hover(game, button)
        assert game.buy_tooltip.tower_type == number
        bg = panel(game)["buy_tooltip_bg"].rect
        assert screen.contains(bg), button
        assert not bg.colliderect(panel(game)[button].rect), button
        assert bg.contains(game.buy_tooltip.key_rect), button
        title = panel(game)["buy_tooltip_title_text"].rect
        assert not title.colliderect(game.buy_tooltip.key_rect), button


@pytest.mark.parametrize("number", [1, 2, 3])
def test_the_tower_tooltip_shows_the_towers_key(game, number):
    hover(game, f"buy_tower_{number}", 0)  # at once, as before
    assert game.buy_tooltip.tower_type == number
    assert game.buy_tooltip.key_rect is not None
    assert shown(game) is None


def test_the_tower_tooltips_keycap_follows_a_rebind(game):
    hover(game, "buy_tower_1", 0)
    narrow = game.buy_tooltip.key_rect.width
    assert game.key_bindings.rebind(TOWER_ACTIONS[0], pygame.K_PAGEDOWN) is None
    assert game.buy_tooltip.key_rect.width > narrow


@pytest.mark.parametrize("popup", ["pause_panel", "victory_panel", "game_over_panel"])
def test_a_popup_hides_the_tower_tooltip(game, popup):
    hover(game, "buy_tower_1", 0)
    getattr(game, popup).open()
    frame(game)
    assert not game.buy_tooltip.is_open


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("language", ["en", "tr"])
def test_the_strikes_tooltip_sits_left_of_its_button(game, size, language):
    resize(game, size)
    game.set_language(language)
    frame(game)
    button = game.skill_bar.button_rect
    game.test_mouse["pos"] = button.center
    frame(game)
    frame(game, DEFAULT_DELAY_MS)

    tooltip = tip(game)
    assert tooltip.text_key == "air_strike.title"
    assert tooltip.action == "tower_4"
    assert pygame.Rect((0, 0), size).contains(tooltip.rect)
    assert tooltip.rect.right <= button.left
