"""Settings saves every change at once (#258): the settings file already holds a
change while the page is still open, so a reloaded browser tab (or a crash)
loses nothing. On a real Game() with saves in a temporary folder; every test
changes something on the page and never leaves it."""

from functools import partial

import pygame
import pytest

import app.game
from app.game import Game
from app.key_bindings import SAVE_KEY
from pygamine import SaveStore


@pytest.fixture(params=["desktop", "web"])
def game(request, monkeypatch, tmp_path, fake_ticks):
    if request.param == "web":
        request.getfixturevalue("browser")
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
    game = Game()
    game.settings_screen.open("main_menu")
    game.update()
    return game


@pytest.fixture
def writes(game):
    """The settings file's writes so far, one entry per `SaveStore.save`."""
    calls: list[dict] = []
    real = game.settings_store.save

    def spy(data):
        calls.append(data)
        real(data)

    game.settings_store.save = spy
    return calls


mouse_state = {"left": False}


@pytest.fixture(autouse=True)
def fake_mouse_state(monkeypatch):
    """What `pygame.mouse.get_pressed()` reports: the helpers below press and
    release the left button in it, a test can also let go "behind the game's
    back" (no MOUSEBUTTONUP)."""
    mouse_state["left"] = False
    monkeypatch.setattr(
        pygame.mouse, "get_pressed", lambda *a, **k: (mouse_state["left"], False, False)
    )


def panel(game):
    return game.panel_manager["settings"]


def event(kind, pos, **fields):
    return pygame.event.Event(kind, pos=pos, **fields)


def press(game, pos):
    game.mouse.position = pos
    mouse_state["left"] = True
    game.handle_event(event(pygame.MOUSEBUTTONDOWN, pos, button=1))


def move(game, pos):
    game.mouse.position = pos
    game.handle_event(event(pygame.MOUSEMOTION, pos, rel=(0, 0), buttons=(1, 0, 0)))
    game.update()


def release(game, pos):
    game.mouse.position = pos
    mouse_state["left"] = False
    game.handle_event(event(pygame.MOUSEBUTTONUP, pos, button=1))
    game.update()


def click(game, name):
    pos = panel(game)[name].rect.center
    press(game, pos)
    release(game, pos)


def drag(game, slider_name, ratio_from, ratio_to, steps=8):
    """A mouse drag along the slider, an update after every move."""
    rect = panel(game)[slider_name].rect
    y = rect.centery
    xs = [
        rect.left + rect.width * (ratio_from + (ratio_to - ratio_from) * i / steps)
        for i in range(steps + 1)
    ]
    press(game, (xs[0], y))
    for x in xs[1:]:
        move(game, (x, y))
    release(game, (xs[-1], y))


def saved(game) -> dict:
    return game.settings_store.load()


def test_opening_and_looking_at_the_page_writes_nothing(game, writes):
    for _ in range(3):
        game.update()
    game.settings_screen.show_tab("keys")
    game.update()
    assert writes == []


def test_a_checkbox_is_saved_at_once(game, writes):
    before = game.toggles["show_fps"]
    click(game, "show_fps_row_button")
    assert game.toggles["show_fps"] is not before
    assert saved(game)["show_fps"] is (not before)
    assert len(writes) == 1


def test_the_language_is_saved_at_once(game, writes):
    game.settings_screen.show_tab("game")
    click(game, "language_next_button")
    assert saved(game)["language"] == "tr"
    assert len(writes) == 1


def test_the_ui_scale_step_is_saved_before_the_panels_follow(game, writes):
    click(game, "ui_scale_next_button")
    assert game.ui_scale_step != game._applied_ui_step  # still waiting to rebuild
    assert saved(game)["ui_scale"] == game.ui_scale_step
    assert len(writes) == 1


def test_a_volume_slider_is_saved_at_once(game, writes):
    game.settings_screen.show_tab("audio")
    drag(game, "sfx_volume_slider", 0.97, 0.25)
    assert saved(game)["sfx_volume"] == pytest.approx(0.25, abs=0.02)


def test_a_speed_slider_is_saved_at_once(game, writes):
    game.settings_screen.show_tab("controls")
    drag(game, "scroll_speed_slider", 0.5, 0.9)
    assert saved(game)["scroll_speed"] == game.camera_speeds["scroll_speed"] != 100


def test_one_slider_drag_writes_once_when_released(game, writes):
    game.settings_screen.show_tab("audio")
    rect = panel(game)["music_volume_slider"].rect
    y = rect.centery
    press(game, (rect.right - 2, y))
    for i in range(1, 9):
        move(game, (rect.right - 2 - i * rect.width // 12, y))
        game.update()
    assert game.audio.music_volume() < 1.0  # the drag changed the volume live
    assert writes == []  # ... and nothing was written while the button was down
    release(game, (rect.right - 2 - 8 * rect.width // 12, y))
    game.update()
    assert len(writes) == 1
    assert writes[0]["music_volume"] == pytest.approx(game.audio.music_volume())
    assert saved(game)["music_volume"] == pytest.approx(game.audio.music_volume())


def test_the_frame_rate_and_window_mode_are_saved_at_once_on_the_desktop(game, writes):
    if app.game.web.is_web():
        pytest.skip("these rows are the desktop's")
    click(game, "frame_rate_next_button")
    assert saved(game)["frame_rate"] == game.frame_rate
    assert len(writes) == 1
    mode = game.window_mode
    click(game, "window_mode_next_button")
    assert game.window_mode != mode
    file = saved(game)
    assert file["window_mode"] == game.window_mode
    assert {key: file.get(key) for key in game.window_settings()} == (
        game.window_settings()
    )
    assert len(writes) == 2


def test_a_plain_rebind_is_saved_once_the_key_was_pressed(game, writes):
    game.settings_screen.show_tab("keys")
    game.settings_screen.rebinder.start("upgrade_planes")
    game.update()
    assert writes == []  # waiting for a key changes nothing yet
    game.handle_event(
        pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_i, mod=0, unicode="i", scancode=0
        )
    )
    game.update()
    assert saved(game)[SAVE_KEY]["upgrade_planes"] == "i"
    assert len(writes) == 1


def key_down(game, key):
    game.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0)
    )
    game.update()


def test_a_swap_is_saved_after_the_answer_not_while_the_question_is_open(game, writes):
    game.settings_screen.show_tab("keys")
    game.settings_screen.rebinder.start("upgrade_planes")
    key_down(game, pygame.K_SPACE)  # Space is the Start / pause key: asks
    assert game.settings_screen.rebinder.question is not None
    game.update()
    assert writes == []
    click(game, "keys_dialog_yes")
    file = saved(game)[SAVE_KEY]
    assert file["upgrade_planes"] == "space" and file["start_pause"] == "u"
    assert len(writes) == 1


def test_answering_no_changes_and_writes_nothing(game, writes):
    game.settings_screen.show_tab("keys")
    game.settings_screen.rebinder.start("upgrade_planes")
    key_down(game, pygame.K_SPACE)
    click(game, "keys_dialog_no")
    game.update()
    assert writes == []


def test_leaving_still_saves(game, writes):
    game.settings_screen.leave()
    assert len(writes) == 1


def test_a_stale_right_button_record_does_not_block_the_save(game, writes):
    game._held_buttons.add(3)  # a right release that never arrived
    click(game, "show_fps_row_button")
    assert saved(game)["show_fps"] is True
    assert len(writes) == 1


def test_a_lost_left_release_does_not_block_the_save_once_the_button_is_up(
    game, writes
):
    game.settings_screen.show_tab("audio")
    rect = panel(game)["sfx_volume_slider"].rect
    y = rect.centery
    press(game, (rect.right - 2, y))
    move(game, (rect.centerx, y))
    assert writes == []  # still dragging
    mouse_state["left"] = False  # let go outside the window: no MOUSEBUTTONUP
    game.update()
    assert 1 in game._held_buttons  # the stale record is still there
    assert len(writes) == 1
    assert saved(game)["sfx_volume"] == pytest.approx(0.5, abs=0.02)
    game.update()
    assert len(writes) == 1
