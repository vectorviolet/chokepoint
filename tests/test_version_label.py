"""The version label (#212): small text in the bottom-right corner of the menus
(never in a battle), shown by the DISPLAY tab's Version label toggle, with the
version read from the bundled pyproject.toml."""

import tomllib
from functools import partial
from pathlib import Path

import pygame
import pytest

import app.game
from app.game import Game
from app.settings_tabs import CHECKED
from pygamine import SaveStore
from util.paths import resource_root

MENUS = ("main_menu", "play_menu", "credits", "settings", "thanks")
SIZES = [(1920, 1080), (1280, 720)]
PROJECT_VERSION = tomllib.loads(
    (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text("utf-8")
)["project"]["version"]


@pytest.fixture
def make_game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    return Game


@pytest.fixture
def game(make_game):
    return make_game()


def resize(game, size):
    game.window = pygame.Surface(size)
    game.set_size(size)
    game.on_canvas_resized(size)


def label_pixels(game) -> bytes:
    """The corner under the label, after drawing the whole frame."""
    game.draw()
    area = game.version_label.rect(game.window).inflate(4, 4)
    return pygame.image.tobytes(game.window.subsurface(area).copy(), "RGB")


def drawn_with_and_without(game) -> tuple[bytes, bytes]:
    game.version_label.enabled = True
    shown = label_pixels(game)
    game.version_label.enabled = False
    return shown, label_pixels(game)


def click(game, name):
    obj = game.panel_manager["settings"][name]
    game.mouse.position = obj.rect.center
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        game.handle_event(pygame.event.Event(kind, button=1, pos=obj.rect.center))


def start_battle(game):
    game.panel_manager.current_panel = "game"
    game._set_started(True)


# ── readable on what is behind it ─────────────────────────────────────────────

MIN_CONTRAST = 4.5  # WCAG AA for normal text


def luminance(color) -> float:
    def channel(value: int) -> float:
        v = value / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in color[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def label_contrast(game) -> float:
    """The label's color, as drawn (its opacity over the background), against
    the average pixel of what is drawn behind it in its corner."""
    game.version_label.enabled = False
    game.draw()
    behind = pygame.transform.average_color(
        game.window.subsurface(game.version_label.rect(game.window))
    )
    style = game.version_label.style
    alpha = style.opacity / 255
    drawn = tuple(c * alpha + b * (1 - alpha) for c, b in zip(style.color, behind))
    return contrast(drawn, behind)


@pytest.mark.parametrize("panel", ["main_menu", "settings"])
def test_the_label_is_readable_on_the_running_menu_demo(game, fake_ticks, panel):
    resize(game, (1920, 1080))
    game.panel_manager.current_panel = panel
    worst = 99.0
    for frame in range(1, 1201):  # the demo's camera wanders over the map
        fake_ticks["t"] += 16
        game.update()
        if frame % 50 == 0:
            worst = min(worst, label_contrast(game))
    assert worst >= MIN_CONTRAST


def test_the_engines_default_style_is_not_readable_there(game, fake_ticks):
    # Why Game sets its own style: pygamine's light gray at opacity 110 fails.
    from pygamine import VersionLabelStyle

    resize(game, (1920, 1080))
    game.version_label.style = VersionLabelStyle()
    for _ in range(300):
        fake_ticks["t"] += 16
        game.update()
    assert label_contrast(game) < MIN_CONTRAST


# ── the text ──────────────────────────────────────────────────────────────────


def test_the_label_reads_the_version_from_pyproject_toml(game):
    assert game.version_label.text == f"v{PROJECT_VERSION}-dev"  # from source


def test_the_project_file_the_builds_bundle_is_the_one_the_label_reads(game):
    # The spec and the web stage copy this file; from source it is found at
    # the resource root, where __main__.py also puts the cwd.
    assert (Path(resource_root()) / "pyproject.toml").is_file()
    assert game.version_label.text.startswith("v")


def test_the_web_build_shows_a_release_version(make_game, browser, monkeypatch):
    # Packaged or web: no "-dev". The web reads pyproject.toml from the cwd,
    # where pygbag runs the staged main.py.
    monkeypatch.chdir(Path(__file__).resolve().parent.parent)
    web_game = make_game()
    assert web_game.version_label.text == f"v{PROJECT_VERSION}"


# ── where it is drawn ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("panel", MENUS)
def test_every_menu_draws_the_label(game, panel, size):
    resize(game, size)
    game.panel_manager.current_panel = panel
    shown, hidden = drawn_with_and_without(game)
    assert shown != hidden


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("panel", MENUS)
def test_the_label_covers_no_menu_button(game, panel, size):
    resize(game, size)
    game.panel_manager.current_panel = panel
    if panel == "settings":
        game.settings_screen.open("main_menu")
    label = game.version_label.rect(game.window)
    buttons = [
        obj
        for obj in game.panel_manager[panel].values()
        if hasattr(obj, "is_clicked") and obj.active and obj.rect.colliderect(label)
    ]
    assert buttons == []


def test_the_label_follows_the_ui_scale(game):
    game._set_ui_scale(125)  # the authored layout's size: scale 1 at 1920x1080
    resize(game, (1920, 1080))
    assert game.version_label.ui_scale == 1.0
    full = game.version_label.rect(game.window)
    resize(game, (1280, 720))
    assert game.version_label.ui_scale == pytest.approx(1280 / 1920)
    assert game.version_label.rect(game.window).height < full.height


def test_settings_opened_from_the_pause_menu_do_not_draw_the_label(game):
    start_battle(game)
    game._open_pause_menu()
    game.settings_screen.open("game")
    assert game.panel_manager.current_panel == "settings"
    shown, hidden = drawn_with_and_without(game)
    assert shown == hidden


def test_settings_opened_from_the_main_menu_draw_the_label(game):
    game.settings_screen.open("main_menu")
    shown, hidden = drawn_with_and_without(game)
    assert shown != hidden


def test_leaving_the_pause_menus_settings_and_opening_them_from_the_menu_shows_it(game):
    start_battle(game)
    game._open_pause_menu()
    game.settings_screen.open("game")
    game.settings_screen.leave()
    game.panel_manager.current_panel = "main_menu"
    shown, hidden = drawn_with_and_without(game)
    assert shown != hidden


def test_a_battle_never_draws_the_label(game):
    start_battle(game)
    shown, hidden = drawn_with_and_without(game)
    assert shown == hidden


def test_the_pause_menu_over_a_battle_never_draws_the_label(game):
    start_battle(game)
    game._open_pause_menu()
    assert game.pause_panel.is_open
    shown, hidden = drawn_with_and_without(game)
    assert shown == hidden


def test_the_game_over_popup_over_a_battle_never_draws_the_label(game):
    start_battle(game)
    game._trigger_game_over()
    assert game.game_over_panel.is_open
    shown, hidden = drawn_with_and_without(game)
    assert shown == hidden


def test_the_victory_popup_over_a_battle_never_draws_the_label(game):
    start_battle(game)
    game._trigger_victory()
    assert game.victory_panel.is_open
    shown, hidden = drawn_with_and_without(game)
    assert shown == hidden


# ── the DISPLAY toggle ────────────────────────────────────────────────────────


def test_the_label_is_on_by_default_and_the_box_is_checked(game):
    game.settings_screen.open("main_menu")
    assert game.version_label.enabled
    assert game.toggles["version_label"] is True
    assert game.panel_manager["settings"]["version_label_check_button"].state == CHECKED


def test_clicking_the_row_toggles_the_label_at_once(game):
    game.settings_screen.open("main_menu")
    box = game.panel_manager["settings"]["version_label_check_button"]
    click(game, "version_label_check_button")
    assert not game.version_label.enabled
    assert box.state is None
    click(game, "version_label_label_text")  # anywhere on the row
    assert game.version_label.enabled
    assert box.state == CHECKED


def test_the_toggle_is_saved_and_loaded(make_game):
    first = make_game()
    first.set_toggle("version_label", False)
    first.save_settings()

    second = make_game()

    assert second.toggles["version_label"] is False
    assert not second.version_label.enabled


def test_reset_turns_the_label_back_on(game):
    game.set_toggle("version_label", False)
    game.reset_settings()
    assert game.toggles["version_label"] is True
    assert game.version_label.enabled


def test_the_row_is_in_the_keyboard_order_and_follows_the_language(game):
    game.settings_screen.open("main_menu")
    names = [
        game.settings_screen.tabs.name_of(b)
        for b in game.settings_screen.tabs.focus_order()
    ]
    assert names.count("version_label_check_button") == 1  # one stop per row
    game.set_language("tr")
    assert game.panel_manager["settings"]["version_label_label_text"].text == (
        "SÜRÜMÜ GÖSTER"
    )
