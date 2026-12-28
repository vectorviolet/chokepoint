"""GameEventsMixin's remaining handlers (test_game_events_start_pause.py
already covers _handle_start_pause specifically). Since most handlers here
call sibling mixin methods directly (self._handle_upgrade_plane_button,
self.settings_screen._cycle_window_size, ...), FakeGame subclasses GameEventsMixin itself
rather than rebinding each cross-call by hand on a bare SimpleNamespace --
every intra-mixin call then just resolves normally through the MRO. Methods
GameEventsMixin expects from Game/GameSaveMixin/Application (_save_game,
cycle_resolution, on_exit_request, ...) are stubbed here and log to
`self.calls` so a test can assert what got invoked without needing a real
Game() (which would load the actual map/panels/assets for no benefit)."""

from types import SimpleNamespace

import pygame
import pytest

from app.game_events import GameEventsMixin
from app.key_bindings import KeyBindings
from app.settings_screen import SettingsScreen
from app.volume_settings import VOLUME_SETTINGS
from domain.game_state import GameState
from util.config_loader import load_tower_config


class FakeButton:
    def __init__(self, clicked=False, focused=False, on_click_sound=None):
        self.clicked = clicked
        self.focused = focused
        self.on_click_sound = on_click_sound
        self.state = "unset"
        self.active = True

    def is_clicked(self, event, mouse_pos) -> bool:
        return self.clicked

    def set_state(self, state) -> None:
        self.state = state


class FakeText:
    def __init__(self):
        self.text = ""

    def set_text(self, text) -> None:
        self.text = text


class FakeScroller:
    def __init__(self):
        self.resets = 0

    def reset(self) -> None:
        self.resets += 1


class FakeAudio:
    def __init__(self):
        self.played = []
        self.master_volume_value = 0.5
        self.sfx_volume_value = 0.5
        self.music_volume_value = 0.5
        self.is_music_paused = False

    def play_sfx(self, path) -> None:
        self.played.append(path)

    def set_master_volume(self, value) -> None:
        self.master_volume_value = value

    def set_sfx_volume(self, value) -> None:
        self.sfx_volume_value = value

    def set_music_volume(self, value) -> None:
        self.music_volume_value = value

    def toggle_music(self) -> None:
        self.is_music_paused = not self.is_music_paused


class FakeLifeLostFeedback:
    def __init__(self):
        self.volume_applied = 0

    def apply_volume(self) -> None:
        self.volume_applied += 1


class FakeSettingsTabs:
    """Records the events the Settings page is told about."""

    def __init__(self):
        self.events = []

    def note_press(self, event, mouse_position) -> None:
        self.events.append((event, mouse_position))


class FakeCamera:
    is_dragging = False

    def __init__(self):
        self.events = []

    def handle_event(self, event, mouse_pos) -> None:
        self.events.append(event)


class FakeTowerController:
    def __init__(self):
        self.events = []

    def handle_event(self, event, mouse_pos, *, ended_drag=False) -> None:
        self.events.append(event)

    def is_over_ui(self, mouse_pos) -> bool:
        return False


class FakeHud:
    """Counts money flashes."""

    def __init__(self):
        self.flashes = 0

    def flash_money(self) -> None:
        self.flashes += 1


class FakeHudSlide:
    def __init__(self):
        self.peeks = []

    def peek(self, name) -> None:
        self.peeks.append(name)


class FakeAssets:
    def sound_path(self, key):
        return f"assets/sfx/{key}.ogg"


class FakeOverlayPanel:
    def __init__(self):
        self.is_open = False

    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def handle_event(self, event, mouse_position) -> None:
        pass  # the popups' keyboard focus: tests/test_menu_navigation.py


class FakePanelManager(dict):
    """dict for `panel_manager["name"]` subscript access, plus a plain
    settable `.current_panel` attribute -- matches pygamine's real
    PanelManager's own dual interface."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_panel = "main_menu"

    def keys(self):
        return dict.keys(self)


def make_game_panel():
    return {
        "menu_button": FakeButton(),
        "start_pause_button": FakeButton(),
        "start_pause_button_icon": FakeButton(),
        "auto_pause_button": FakeButton(),
        "keep_placing_button": FakeButton(),
        "speed_toggle_button": FakeButton(),
        "upgrade_plane_button": FakeButton(),
        "repair_all_button": FakeButton(),
        "tower_info_upgrade_button": FakeButton(),
        "tower_info_sell_button": FakeButton(),
        "obstacle_info_clear_button": FakeButton(),
        "buy_tower_4": FakeButton(),
        "victory_continue": FakeButton(),
        "victory_play_again": FakeButton(),
        "victory_main_menu": FakeButton(),
        "gameover_play_again": FakeButton(),
        "gameover_main_menu": FakeButton(),
        "pause_back": FakeButton(),
        "pause_settings": FakeButton(),
        "pause_music": FakeButton(),
        "pause_main_menu": FakeButton(),
        "pause_music_text": FakeText(),
    }


PLANE_UPGRADE_PRICE = load_tower_config().plane_upgrade_price


class FakeGame(GameEventsMixin):
    _music_started = True  # the track plays: the switch only pauses and resumes

    def update_frame_rate(self):  # the refresh rate is read again on opening Settings
        pass

    def __init__(self, *, has_saved_game=False, money=10_000):
        self.panel_manager = FakePanelManager(
            {
                "main_menu": {
                    "play": FakeButton(),
                    "credits": FakeButton(),
                    "settings": FakeButton(),
                    "exit": FakeButton(),
                    "music_toggle_icon": FakeButton(),
                },
                "play_menu": {
                    "continue_game": FakeButton(),
                    "new_game": FakeButton(),
                    "back": FakeButton(),
                    "music_toggle_icon": FakeButton(),
                },
                "credits": {
                    "back": FakeButton(),
                    "music_toggle_icon": FakeButton(),
                    "credits_scroller": FakeScroller(),
                },
                "settings": {
                    "back": FakeButton(),
                    "reset": FakeButton(),
                    "window_size_back_button": FakeButton(),
                    "window_size_next_button": FakeButton(),
                    "window_mode_back_button": FakeButton(),
                    "window_mode_next_button": FakeButton(),
                    "tab_display_button": FakeButton(),
                    "tab_audio_button": FakeButton(),
                    "tab_game_button": FakeButton(),
                    "tab_controls_button": FakeButton(),
                    "tab_keys_button": FakeButton(),
                    "music_toggle_icon": FakeButton(),
                },
                "game": make_game_panel(),
            }
        )
        self.mouse = type(
            "M", (), {"position": (0, 0), "scale": (1.0, 1.0), "offset": (0.0, 0.0)}
        )()
        # The real Settings page over this fake game; what it would ask of the
        # rest of Game and its own panel refreshes are stubbed below (they log
        # to `self.calls`).
        self.key_bindings = KeyBindings()
        self.settings_screen = SettingsScreen(self)
        self.settings_screen.tabs = FakeSettingsTabs()
        self.settings_screen.show_tab = self._show_settings_tab
        self.settings_screen._refresh_window_size_label = (
            self._refresh_window_size_label
        )
        self.settings_screen._refresh_window_mode_label = (
            self._refresh_window_mode_label
        )
        self.settings_screen._refresh_volume_label = self._refresh_volume_label
        self.audio = FakeAudio()
        self.click_sound_path = "assets/sfx/click.ogg"
        self.game_state = GameState(start_money=money, start_lives=10)
        self.tower_config = load_tower_config()
        self.camera = FakeCamera()
        self.tower_controller = FakeTowerController()
        self.tower_info = SimpleNamespace(tower=None)  # no tower panel open
        self.obstacle_info = SimpleNamespace(obstacle=None)
        self.hud = FakeHud()
        self.hud_slide = FakeHudSlide()
        self.assets = FakeAssets()
        self.keep_placing = False
        self.menu_controllers = {"credits": SimpleNamespace(focus=lambda: None)}
        self.pause_panel = FakeOverlayPanel()
        self.victory_panel = FakeOverlayPanel()
        self.game_over_panel = FakeOverlayPanel()
        self._resume_on_unpause = False
        self._has_saved_game_value = has_saved_game
        self.life_lost_feedback = FakeLifeLostFeedback()
        self.calls: list = []

    # -- stand-ins for GameSaveMixin / Game / Application ---------------------
    def _has_saved_game(self) -> bool:
        return self._has_saved_game_value

    def apply_ui_scale(self) -> None:
        pass  # no pending UI scale resize here (tests/test_ui_scale.py)

    def _start_new_game(self) -> None:
        self.calls.append("_start_new_game")

    def _load_game(self) -> None:
        self.calls.append("_load_game")

    def _save_game(self) -> None:
        self.calls.append("_save_game")

    def save_settings(self) -> None:
        self.calls.append("save_settings")

    left_button_down = False

    def note_saved_settings(
        self,
    ) -> None:  # Settings' own saving: test_settings_autosave
        pass

    def save_settings_if_changed(self) -> None:
        pass

    def _show_settings_tab(self, key, *, focus_tab=False) -> None:
        self.calls.append(("_show_settings_tab", key))

    def reset_settings(self) -> None:
        self.calls.append("reset_settings")

    def cycle_resolution(self, step) -> None:
        self.calls.append(("cycle_resolution", step))

    def cycle_window_mode(self, step) -> None:
        self.calls.append(("cycle_window_mode", step))

    def _refresh_window_size_label(self) -> None:
        self.calls.append("_refresh_window_size_label")

    def _refresh_window_mode_label(self) -> None:
        self.calls.append("_refresh_window_mode_label")

    def _refresh_volume_label(self, volume) -> None:
        self.calls.append(("_refresh_volume_label", volume.key))

    def on_exit_request(self) -> None:
        self.calls.append("on_exit_request")


def click_up():
    return pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(0, 0))


# ── activate ────────────────────────────────────────────────────────────────


def test_activate_true_on_click_and_plays_the_default_click_sound():
    game = FakeGame()
    button = FakeButton(clicked=True)

    assert game.activate(button, click_up()) is True
    assert game.audio.played == [game.click_sound_path]


def test_activate_true_on_focused_space_keyup():
    game = FakeGame()
    button = FakeButton(focused=True)
    event = pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE)

    assert game.activate(button, event) is True


def test_activate_false_on_space_keyup_when_not_focused():
    game = FakeGame()
    button = FakeButton(focused=False)
    event = pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE)

    assert game.activate(button, event) is False
    assert game.audio.played == []


def test_activate_prefers_the_buttons_own_click_sound():
    game = FakeGame()
    button = FakeButton(clicked=True, on_click_sound="assets/sfx/special.ogg")

    game.activate(button, click_up())

    assert game.audio.played == ["assets/sfx/special.ogg"]


# ── main menu ────────────────────────────────────────────────────────────────


def test_main_menu_play_with_a_saved_game_opens_play_menu():
    game = FakeGame(has_saved_game=True)
    game.panel_manager["main_menu"]["play"].clicked = True

    game._handle_main_menu_event(click_up())

    assert game.panel_manager.current_panel == "play_menu"
    assert "_start_new_game" not in game.calls


def test_main_menu_play_without_a_saved_game_starts_a_new_game():
    game = FakeGame(has_saved_game=False)
    game.panel_manager["main_menu"]["play"].clicked = True

    game._handle_main_menu_event(click_up())

    assert "_start_new_game" in game.calls


def test_main_menu_credits_and_settings_and_exit():
    game = FakeGame()
    game.panel_manager["main_menu"]["credits"].clicked = True
    game._handle_main_menu_event(click_up())
    assert game.panel_manager.current_panel == "credits"

    game2 = FakeGame()
    game2.panel_manager["main_menu"]["settings"].clicked = True
    game2._handle_main_menu_event(click_up())
    assert game2.panel_manager.current_panel == "settings"

    game3 = FakeGame()
    game3.panel_manager["main_menu"]["exit"].clicked = True
    game3._handle_main_menu_event(click_up())
    assert "on_exit_request" in game3.calls


# ── play menu ────────────────────────────────────────────────────────────────


def test_play_menu_continue_loads_the_saved_game():
    game = FakeGame()
    game.panel_manager["play_menu"]["continue_game"].clicked = True

    game._handle_play_menu_event(click_up())

    assert "_load_game" in game.calls


def test_play_menu_new_game_starts_fresh():
    game = FakeGame()
    game.panel_manager["play_menu"]["new_game"].clicked = True

    game._handle_play_menu_event(click_up())

    assert "_start_new_game" in game.calls


def test_play_menu_back_returns_to_main_menu():
    game = FakeGame()
    game.panel_manager["play_menu"]["back"].clicked = True

    game._handle_play_menu_event(click_up())

    assert game.panel_manager.current_panel == "main_menu"


# ── credits ──────────────────────────────────────────────────────────────────


def test_opening_credits_restarts_the_scroll_each_time():
    game = FakeGame()
    scroller = game.panel_manager["credits"]["credits_scroller"]
    game.panel_manager["main_menu"]["credits"].clicked = True

    game._handle_main_menu_event(click_up())
    game.panel_manager.current_panel = "main_menu"
    game._handle_main_menu_event(click_up())

    assert scroller.resets == 2


def test_credits_back_returns_to_main_menu():
    game = FakeGame()
    game.panel_manager["credits"]["back"].clicked = True

    game._handle_credits_event(click_up())

    assert game.panel_manager.current_panel == "main_menu"


# ── settings ─────────────────────────────────────────────────────────────────


def test_settings_back_saves_and_returns_to_main_menu():
    game = FakeGame()
    game.panel_manager["settings"]["back"].clicked = True

    game.settings_screen._handle_buttons(click_up())

    assert "save_settings" in game.calls
    assert game.panel_manager.current_panel == "main_menu"


def test_settings_reset():
    game = FakeGame()
    game.panel_manager["settings"]["reset"].clicked = True

    game.settings_screen._handle_buttons(click_up())

    assert "reset_settings" in game.calls


def test_settings_window_size_back_and_next():
    game = FakeGame()
    game.panel_manager["settings"]["window_size_back_button"].clicked = True
    game.settings_screen._handle_buttons(click_up())
    assert ("cycle_resolution", -1) in game.calls
    assert "_refresh_window_size_label" in game.calls

    game2 = FakeGame()
    game2.panel_manager["settings"]["window_size_next_button"].clicked = True
    game2.settings_screen._handle_buttons(click_up())
    assert ("cycle_resolution", 1) in game2.calls


def test_settings_window_mode_back_and_next():
    game = FakeGame()
    game.panel_manager["settings"]["window_mode_back_button"].clicked = True
    game.settings_screen._handle_buttons(click_up())
    assert ("cycle_window_mode", -1) in game.calls
    assert "_refresh_window_mode_label" in game.calls
    assert "_refresh_window_size_label" in game.calls

    game2 = FakeGame()
    game2.panel_manager["settings"]["window_mode_next_button"].clicked = True
    game2.settings_screen._handle_buttons(click_up())
    assert ("cycle_window_mode", 1) in game2.calls


@pytest.mark.parametrize("volume", VOLUME_SETTINGS, ids=lambda v: v.key)
def test_on_volume_changed(volume):
    game = FakeGame()

    game.settings_screen._on_volume_changed(volume, 0.25)

    assert getattr(game.audio, f"{volume.key}_value") == 0.25
    assert ("_refresh_volume_label", volume.key) in game.calls
    assert game.life_lost_feedback.volume_applied == 1  # a ringing bell follows


# ── game panel ───────────────────────────────────────────────────────────────


def test_game_event_menu_button_opens_the_pause_menu():
    game = FakeGame()
    game.panel_manager.current_panel = "game"
    game.game_state.is_started = True
    game.panel_manager["game"]["menu_button"].clicked = True

    game._handle_game_event(click_up())

    assert game.pause_panel.is_open
    assert game.game_state.is_started is False
    assert "_save_game" not in game.calls
    assert game.panel_manager.current_panel == "game"
    assert game.camera.events == []  # returned early -- rest of the panel never runs


def test_game_event_with_the_pause_menu_open_goes_only_to_the_menu():
    game = FakeGame()
    game._open_pause_menu()
    event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)

    game._handle_game_event(event)

    assert game.pause_panel.is_open
    assert game.game_state.is_started is False  # Space didn't start the run
    assert game.camera.events == []
    assert game.tower_controller.events == []


def test_pause_menu_main_menu_saves_and_leaves():
    game = FakeGame()
    game.panel_manager.current_panel = "game"
    game.game_state.is_started = True
    game._open_pause_menu()
    game.panel_manager["game"]["pause_main_menu"].clicked = True

    game._handle_game_event(click_up())

    assert not game.pause_panel.is_open
    assert game.game_state.is_started is False
    assert "_save_game" in game.calls
    assert game.panel_manager.current_panel == "main_menu"


def test_pause_menu_settings_back_returns_to_the_pause_menu():
    game = FakeGame()
    game.panel_manager.current_panel = "game"
    game._open_pause_menu()
    game.panel_manager["game"]["pause_settings"].clicked = True
    game._handle_game_event(click_up())
    assert game.panel_manager.current_panel == "settings"

    game.panel_manager["settings"]["back"].clicked = True
    game.settings_screen._handle_buttons(click_up())

    assert "save_settings" in game.calls
    assert game.panel_manager.current_panel == "game"
    assert game.pause_panel.is_open


def test_pause_menu_music_toggles_saves_and_syncs_every_toggle():
    game = FakeGame()
    game._open_pause_menu()
    game.panel_manager["game"]["pause_music"].clicked = True

    game._handle_game_event(click_up())

    assert game.audio.is_music_paused is True
    assert "save_settings" in game.calls
    assert game.panel_manager["game"]["pause_music_text"].text == "MUSIC: OFF"
    assert game.panel_manager["main_menu"]["music_toggle_icon"].state == "paused"


@pytest.mark.parametrize("was_running", [True, False])
def test_pause_menu_back_restores_the_run_as_it_was(was_running):
    game = FakeGame()
    game.game_state.is_started = was_running
    game._open_pause_menu()
    assert game.game_state.is_started is False
    game.panel_manager["game"]["pause_back"].clicked = True

    game._handle_game_event(click_up())

    assert not game.pause_panel.is_open
    assert game.game_state.is_started is was_running


def test_game_event_normal_flow_forwards_to_camera_and_tower_controller():
    game = FakeGame()
    event = click_up()

    game._handle_game_event(event)

    assert game.camera.events == [event]
    assert game.tower_controller.events == [event]


def test_game_event_space_bar_still_starts_the_game():
    game = FakeGame()
    event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)

    game._handle_game_event(event)

    assert game.game_state.is_started is True


def test_game_event_routes_to_victory_popup_when_open():
    game = FakeGame()
    game.victory_panel.open()
    game.panel_manager["game"]["victory_play_again"].clicked = True

    game._handle_game_event(click_up())

    assert not game.victory_panel.is_open
    assert "_start_new_game" in game.calls
    assert game.camera.events == []  # never reached the normal game-panel path


def test_game_event_routes_to_gameover_popup_when_open():
    game = FakeGame()
    game.game_over_panel.open()
    game.panel_manager["game"]["gameover_play_again"].clicked = True

    game._handle_game_event(click_up())

    assert not game.game_over_panel.is_open
    assert "_start_new_game" in game.calls


# ── victory popup ────────────────────────────────────────────────────────────


def test_victory_continue_resumes_the_game():
    game = FakeGame()
    game.victory_panel.open()
    game.panel_manager["game"]["victory_continue"].clicked = True

    game._handle_victory_popup_event(click_up())

    assert not game.victory_panel.is_open
    assert game.game_state.is_started is True
    assert game.panel_manager["game"]["start_pause_button_icon"].state == "pause"


def test_victory_main_menu_saves_and_exits_to_menu():
    game = FakeGame()
    game.victory_panel.open()
    game.panel_manager["game"]["victory_main_menu"].clicked = True

    game._handle_victory_popup_event(click_up())

    assert not game.victory_panel.is_open
    assert game.game_state.is_started is False
    assert "_save_game" in game.calls
    assert game.panel_manager.current_panel == "main_menu"


# ── game over popup ──────────────────────────────────────────────────────────


def test_gameover_main_menu_returns_to_menu():
    game = FakeGame()
    game.game_over_panel.open()
    game.panel_manager["game"]["gameover_main_menu"].clicked = True

    game._handle_gameover_popup_event(click_up())

    assert not game.game_over_panel.is_open
    assert game.panel_manager.current_panel == "main_menu"


def test_gameover_main_menu_does_not_save_a_lost_run():
    game = FakeGame()
    game.game_over_panel.open()
    game.panel_manager["game"]["gameover_main_menu"].clicked = True

    game._handle_gameover_popup_event(click_up())

    assert "_save_game" not in game.calls


@pytest.mark.parametrize("save", [True, False])
def test_leaving_a_run_stops_it_and_saves_only_when_asked(save):
    game = FakeGame()
    game.panel_manager.current_panel = "game"
    game._set_started(True)

    game._leave_run_for_main_menu(save=save)

    assert game.game_state.is_started is False
    assert game.panel_manager["game"]["start_pause_button_icon"].state is None
    assert game.calls.count("_save_game") == int(save)
    assert game.panel_manager.current_panel == "main_menu"


def test_pause_menu_main_menu_clears_the_focus_loss_pause_and_the_resume_flag():
    game = FakeGame()
    game._paused_by_focus_loss = True
    game._open_pause_menu()
    game._resume_on_unpause = True

    game._leave_game_for_main_menu()

    assert game._paused_by_focus_loss is False
    assert game._resume_on_unpause is False
    assert not game.pause_panel.is_open
    assert "_save_game" in game.calls


# ── plane upgrade ────────────────────────────────────────────────────────────


def test_upgrade_plane_succeeds_with_enough_money():
    game = FakeGame(money=PLANE_UPGRADE_PRICE)
    game.panel_manager["game"]["upgrade_plane_button"].clicked = True

    game._handle_upgrade_plane_button(click_up())

    assert game.game_state.money == 0
    assert game.game_state.plane_level == 2
    assert game.audio.played == ["assets/sfx/click.ogg"]
    # (The plane's buy button takes its lvl2 look, and this button its maxed
    # look, from GameHUD's money listener; tests/test_keep_placing.py checks
    # that in a real Game.)


def test_upgrade_plane_fails_with_insufficient_money():
    game = FakeGame(money=PLANE_UPGRADE_PRICE - 1)
    game.panel_manager["game"]["upgrade_plane_button"].clicked = True

    game._handle_upgrade_plane_button(click_up())

    assert game.game_state.money == PLANE_UPGRADE_PRICE - 1
    assert game.game_state.plane_level == 1
    # Refused like an unaffordable tower: the denied sound and a money flash.
    assert game.audio.played == ["assets/sfx/denied.ogg"]  # no click on top
    assert game.hud.flashes == 1
    assert game.hud_slide.peeks == ["money"]


def test_upgrade_plane_is_a_one_time_purchase():
    game = FakeGame(money=50_000)
    game.game_state.plane_level = 2
    game.panel_manager["game"]["upgrade_plane_button"].clicked = True

    game._handle_upgrade_plane_button(click_up())

    assert game.game_state.money == 50_000  # unchanged -- already at level 2
    assert game.audio.played == []  # maxed: no click, no denied sound
    assert game.hud.flashes == 0


def test_upgrade_plane_button_not_clicked_is_a_no_op():
    game = FakeGame(money=50_000)

    game._handle_upgrade_plane_button(click_up())

    assert game.game_state.money == 50_000
    assert game.game_state.plane_level == 1


def test_buy_plane_upgrade_is_the_buttons_rule():
    """The rule the button and the balance simulator share: bought once,
    only when affordable, plane level first."""
    game = FakeGame(money=PLANE_UPGRADE_PRICE - 1)
    assert game._buy_plane_upgrade() is False
    assert (game.game_state.money, game.game_state.plane_level) == (
        PLANE_UPGRADE_PRICE - 1,
        1,
    )

    game.game_state.money = PLANE_UPGRADE_PRICE + 10
    levels_seen = []
    game.game_state.add_money_listener(
        lambda money: levels_seen.append(game.game_state.plane_level)
    )
    assert game._buy_plane_upgrade() is True
    assert (game.game_state.money, game.game_state.plane_level) == (10, 2)
    assert levels_seen == [2]  # the money listener already sees level 2
    assert game.audio.played == []  # sounds are the button's business

    game.game_state.money = 50_000
    assert game._buy_plane_upgrade() is False  # one-time
    assert game.game_state.money == 50_000


# ── speed toggle ─────────────────────────────────────────────────────────────


def test_speed_toggle_cycles_1_2_4_and_back_to_1():
    game = FakeGame()
    game.panel_manager["game"]["speed_toggle_button"].clicked = True

    game._handle_speed_toggle(click_up())
    assert game.game_state.speed == 2
    assert game.panel_manager["game"]["speed_toggle_button"].state == "x2_active"

    game._handle_speed_toggle(click_up())
    assert game.game_state.speed == 4
    assert game.panel_manager["game"]["speed_toggle_button"].state == "x4_active"

    game._handle_speed_toggle(click_up())
    assert game.game_state.speed == 1
    assert game.panel_manager["game"]["speed_toggle_button"].state is None


def test_speed_toggle_not_clicked_is_a_no_op():
    game = FakeGame()

    game._handle_speed_toggle(click_up())

    assert game.game_state.speed == 1


# ── music toggle ─────────────────────────────────────────────────────────────


def test_toggle_music_updates_every_panels_icon():
    game = FakeGame()

    game._toggle_music()

    assert game.audio.is_music_paused is True
    for tab in ("main_menu", "play_menu", "credits", "settings"):
        assert game.panel_manager[tab]["music_toggle_icon"].state == "paused"

    game._toggle_music()

    assert game.audio.is_music_paused is False
    for tab in ("main_menu", "play_menu", "credits", "settings"):
        assert game.panel_manager[tab]["music_toggle_icon"].state is None


def test_the_game_panel_has_no_music_toggle():
    game = FakeGame()

    game._toggle_music()  # skips the game panel rather than failing on it

    assert "music_toggle_icon" not in game.panel_manager["game"]


def test_settings_events_tell_the_page_about_held_slider_presses():
    game = FakeGame()
    game.panel_manager["settings"]["back"].clicked = True
    event = click_up()

    game.settings_screen._handle_buttons(event)

    assert game.settings_screen.tabs.events == [(event, game.mouse.position)]


def test_settings_tab_click_opens_that_tab():
    game = FakeGame()
    game.panel_manager["settings"]["tab_audio_button"].clicked = True

    game.settings_screen._handle_buttons(click_up())

    assert ("_show_settings_tab", "audio") in game.calls
