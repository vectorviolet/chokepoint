"""Game itself (app/game.py) -- constructing a real Game() needs the full
YAML-driven panel/asset/tilemap stack for no benefit here (same reasoning
test_game_events_start_pause.py already established for its mixins).
Instead these build a bare Game instance via object.__new__(Game), which
skips __init__ entirely, then attach only the attributes the method under
test actually touches. Because it's a real Game (not a re-implemented
fake), every inherited method -- GameEventsMixin.activate, GameSaveMixin's
_sync_game_ui, Game's own _trigger_victory, etc. -- resolves normally
through the real MRO with no manual rebinding needed.
"""

import contextlib
from types import SimpleNamespace

import pygame
import pytest
from pygame import Rect

from ui.overlay_panel import (
    GAMEOVER_POPUP_OBJECTS,
    SELL_ALL_OBJECTS,
    PAUSE_PANEL_OBJECTS,
    VICTORY_POPUP_OBJECTS,
    OverlayPanel,
)
from app.menu_actions import HeldKeys
from app.key_bindings import KeyBindings
from app.select_all_key import SelectAllKey
from app.settings_screen import SettingsScreen
from app.game import Game, WIN_WAVE
from util.constants import TICK_MS, MAX_FRAME_MS
from domain.game_state import GameState
from pygamine import Application, Camera


class Spy:
    """A zero/one-arg callable that records every call -- assigned directly
    as an instance attribute so `self.name(...)` calls it unbound (the
    closure already has what it needs, so it never needs a `self` param)."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)


class FakeGuiObject:
    def __init__(self):
        self.active = False
        self.state = "unset"

    def set_state(self, state) -> None:
        self.state = state

    def is_clicked(self, event, mouse_pos) -> bool:
        return False


class FakePanel(dict):
    pass


class FakePanelManager(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_panel = "main_menu"

    def keys(self):
        return dict.keys(self)

    def update(self):
        pass

    def handle_event(self, event, pos):
        pass

    def draw(self, surface):
        pass


def make_game_panel():
    panel = FakePanel()
    panel["start_pause_button_icon"] = FakeGuiObject()
    for name in VICTORY_POPUP_OBJECTS:
        panel[name] = FakeGuiObject()
    for name in GAMEOVER_POPUP_OBJECTS:
        panel[name] = FakeGuiObject()
    for name in (*PAUSE_PANEL_OBJECTS, *SELL_ALL_OBJECTS):
        panel[name] = FakeGuiObject()
    return panel


def make_game(**overrides):
    game = object.__new__(Game)
    # Application forwards mouse, window, ... to its Display (pygamine 0.29.0);
    # a bare namespace stands in for it so tests can set those attributes.
    game.display = SimpleNamespace()
    game.mouse = SimpleNamespace(position=(0, 0))
    game.key_bindings = KeyBindings()
    game.settings_screen = SettingsScreen(game)
    game.settings_screen.tabs = SimpleNamespace(refresh=Spy(), note_input=Spy())
    game.game_state = GameState(start_money=500, start_lives=10)
    game.panel_manager = FakePanelManager({"game": make_game_panel()})
    game._bind_popup_objects()
    game.pause_panel = OverlayPanel(game.panel_manager, PAUSE_PANEL_OBJECTS)
    game.victory_panel = OverlayPanel(game.panel_manager, VICTORY_POPUP_OBJECTS)
    game.game_over_panel = OverlayPanel(game.panel_manager, GAMEOVER_POPUP_OBJECTS)
    game.sell_question = OverlayPanel(game.panel_manager, SELL_ALL_OBJECTS)
    game.select_all_key = SelectAllKey()
    game._update_area = Spy()  # the area selection: tests/test_area_select.py
    game._draw_area = Spy()
    game._resume_on_unpause = False
    game.ui_scale_step = game._applied_ui_step = 100
    game._ui_scale_wait_ms = None
    game._held_buttons = set()
    game.menu_controllers = {}
    game.play_page = SimpleNamespace(open_popup=None)
    game._held_keys, game._shown, game._panel_builds = HeldKeys(), None, 0
    game.save_settings_if_changed = Spy()  # tests/test_settings_autosave.py
    game.towers = []
    game.enemies = []
    game.wave_manager = None
    game.aiming = False  # the air strike has its own tests (test_air_strike.py)
    game.skill_bar = SimpleNamespace(draw=Spy(), update=Spy())
    game._update_skill = Spy()
    game._draw_strike_aim = Spy()
    game._construction_complete = True
    game._last_frame_ticks = None
    game._tick_backlog_ms = 0.0
    game._window_focused = True
    game._focus_lost_pending = False
    game._swallow_press_until = None
    game._swallow_release = False
    game._web_windowed_wanted = False
    game._update_cursor = Spy()  # the cursor has its own tests (test_game_cursor.py)
    game.camera = SimpleNamespace(is_dragging=False)  # update() asks, for a drag to end
    game.toggles = {
        "pause_on_focus_loss": True,
        "hide_tower_panel_while_placing": False,
        "show_fps": False,
    }
    game.fps_counter = SimpleNamespace(update=Spy(), reset=Spy())
    game.tower_controller = SimpleNamespace(is_construct_mode=lambda: False)
    game.life_lost_feedback = SimpleNamespace(lives_lost=Spy(), update=Spy())
    game.path_arrows = SimpleNamespace(update=Spy())
    game.flight_arrows = SimpleNamespace(update=Spy())
    game.tower_info = SimpleNamespace(show=Spy(), draw_hp_fill=Spy())
    game.obstacle_info = SimpleNamespace(show=Spy(), draw_outline=Spy())
    game.buy_tooltip = SimpleNamespace(update=Spy())
    game.hud_tooltips = SimpleNamespace(
        update=lambda **shown: None, hide=Spy(), handle_event=Spy(), draw=Spy()
    )
    for key, value in overrides.items():
        setattr(game, key, value)
    return game


# ── IGameContext properties ──────────────────────────────────────────────────


def test_speed_reads_from_game_state():
    game = make_game()
    game.game_state.speed = 3
    assert game.speed == 3


def test_map_dimensions_read_from_the_tilemap():
    game = make_game(tilemap=SimpleNamespace(map_width=3008, map_height=2176))
    assert game.map_width == 3008
    assert game.map_height == 2176


def test_increase_money_delegates_to_game_state():
    game = make_game()
    game.increase_money(50)
    assert game.game_state.money == 550


# ── victory popup ────────────────────────────────────────────────────────────


def test_clearing_the_win_wave_triggers_victory():
    game = make_game(auto_pause=False)
    game.game_state.level = WIN_WAVE
    game.game_state.is_started = True

    game._on_wave_cleared()

    assert game.game_state.has_won is True
    assert game.game_state.is_started is False
    assert game.panel_manager["game"]["start_pause_button_icon"].state is None
    assert game.victory_panel.is_open is True
    assert all(game.panel_manager["game"][n].active for n in VICTORY_POPUP_OBJECTS)
    # Before the next round: the counter still shows the round just cleared.
    assert game.game_state.level == WIN_WAVE


@pytest.mark.parametrize("level", [1, WIN_WAVE - 1, WIN_WAVE + 1])
def test_clearing_another_wave_does_not_trigger_victory(level):
    game = make_game(auto_pause=False)
    game.game_state.level = level
    game.game_state.is_started = True

    game._on_wave_cleared()

    assert game.game_state.has_won is False
    assert game.victory_panel.is_open is False
    assert game.game_state.is_started is True


def test_already_won_does_not_retrigger_victory():
    game = make_game(auto_pause=False)
    game.game_state.level = WIN_WAVE
    game.game_state.has_won = True

    game._on_wave_cleared()  # should be a no-op, not re-open the popup

    assert game.victory_panel.is_open is False


def test_with_auto_pause_on_clearing_the_win_wave_still_opens_the_popup():
    game = make_game(auto_pause=True)
    game.game_state.level = WIN_WAVE
    game.game_state.is_started = True

    game._on_wave_cleared()

    assert game.victory_panel.is_open is True
    assert game.game_state.is_started is False


def test_reaching_the_round_after_the_win_wave_does_not_trigger_victory():
    """The popup opened on clearing round WIN_WAVE; the next round starting
    is just a round starting."""
    game = make_game(auto_pause=False)
    game.game_state.level = WIN_WAVE

    game.game_state.advance_level()  # no level listener opens it

    assert game.victory_panel.is_open is False
    assert game.game_state.has_won is False


def test_close_victory_popup_deactivates_every_victory_object():
    game = make_game()
    game._trigger_victory()

    game.victory_panel.close()

    assert game.victory_panel.is_open is False
    assert all(not game.panel_manager["game"][n].active for n in VICTORY_POPUP_OBJECTS)


# ── game over popup ──────────────────────────────────────────────────────────


def test_trigger_game_over_activates_every_gameover_object():
    game = make_game()

    game._trigger_game_over()

    assert game.game_state.is_started is False
    assert game.panel_manager["game"]["start_pause_button_icon"].state is None
    assert game.game_over_panel.is_open is True
    assert all(game.panel_manager["game"][n].active for n in GAMEOVER_POPUP_OBJECTS)


def test_close_gameover_popup_deactivates_every_gameover_object():
    game = make_game()
    game._trigger_game_over()

    game.game_over_panel.close()

    assert game.game_over_panel.is_open is False
    assert all(not game.panel_manager["game"][n].active for n in GAMEOVER_POPUP_OBJECTS)


# ── canvas resize ─────────────────────────────────────────────────────────────


def test_on_canvas_resized_is_a_no_op_before_construction_completes():
    game = make_game(_construction_complete=False)
    game._reflow_camera = Spy()
    game._reflow_panels = Spy()

    game.on_canvas_resized((800, 600))

    assert game._reflow_camera.calls == []
    assert game._reflow_panels.calls == []


def test_on_canvas_resized_reflows_camera_and_panels_once_constructed():
    game = make_game(_construction_complete=True)
    game._reflow_camera = Spy()
    game._reflow_panels = Spy()
    game._apply_frame_rate = (
        Spy()
    )  # the refresh rate is read again (test_frame_rate.py)

    game.on_canvas_resized((800, 600))

    assert game._reflow_camera.calls == [((800, 600),)]
    assert game._reflow_panels.calls == [((800, 600),)]
    assert len(game._apply_frame_rate.calls) == 1


def test_reflow_camera_updates_game_area_and_clamps_the_camera():
    game_area = Rect(0, 0, 1536, 1080)
    camera = Camera(game_area, 3008, 2176, scroll_rect=Rect(0, 0, 1536, 1080))
    game = make_game(game_area=game_area, camera=camera)

    game._reflow_camera((640, 480))

    assert (game.game_area.width, game.game_area.height) == (640, 480)
    assert (game.camera.scroll_rect.width, game.camera.scroll_rect.height) == (640, 480)


# ── update dispatch ──────────────────────────────────────────────────────────


def test_update_on_a_menu_panel_runs_the_menu_demo_by_elapsed_real_time(fake_ticks):
    game = make_game()
    game.panel_manager.current_panel = "main_menu"
    game.menu_demo = SimpleNamespace(update=Spy())

    fake_ticks["t"] = 1000
    game.update()  # first frame: nothing elapsed yet
    fake_ticks["t"] = 1040
    game.update()

    assert game.menu_demo.update.calls == [(0.0,), (40.0,)]


def test_update_on_settings_also_refreshes_the_window_mode_label():
    game = make_game()
    game.panel_manager.current_panel = "settings"
    game.menu_demo = SimpleNamespace(update=Spy())
    game.settings_screen._refresh_window_mode_label = Spy()

    game.update()

    assert len(game.settings_screen._refresh_window_mode_label.calls) == 1


def test_update_on_settings_lights_the_row_under_the_mouse():
    game = make_game(mouse=SimpleNamespace(position=(321, 123)))
    game.panel_manager.current_panel = "settings"
    game.menu_demo = SimpleNamespace(update=Spy())
    game.settings_screen._refresh_window_mode_label = Spy()

    game.update()

    assert game.settings_screen.tabs.refresh.calls == [((321, 123),)]


def test_update_outside_settings_leaves_the_settings_page_alone():
    game = make_game()
    game.panel_manager.current_panel = "main_menu"
    game.menu_demo = SimpleNamespace(update=Spy())

    game.update()

    assert game.settings_screen.tabs.refresh.calls == []


def test_update_on_the_game_panel_calls_update_game_with_the_frame_time(fake_ticks):
    game = make_game()
    game.panel_manager.current_panel = "game"
    game._update_game = Spy()

    fake_ticks["t"] = 500
    game.update()
    fake_ticks["t"] = 520
    game.update()

    assert game._update_game.calls == [(0.0,), (20.0,)]


def test_elapsed_frame_ms_is_capped_so_a_stall_is_not_replayed(fake_ticks):
    game = make_game()
    fake_ticks["t"] = 0
    game._elapsed_frame_ms()

    fake_ticks["t"] = 10_000  # e.g. ten seconds spent dragging the window
    assert game._elapsed_frame_ms() == MAX_FRAME_MS


def make_updating_game():
    game = make_game()
    game.camera = Camera(Rect(0, 0, 800, 600), 2000, 2000)
    game.camera.update_with_mouse = Spy()
    game.mouse = SimpleNamespace(position=(1, 2), update=Spy())
    game.tower_controller = SimpleNamespace(
        update_cursor=Spy(), is_construct_mode=lambda: False
    )
    game.hud_slide = SimpleNamespace(
        update=Spy(),
        set_placement_hidden=Spy(),
        shown=True,
        is_sliding=False,
        groups={
            name: SimpleNamespace(shown=True)
            for name in ("controls", "tower_info", "skill")
        },
    )
    game.hud = SimpleNamespace(update=Spy())
    game.kill_feedback = SimpleNamespace(update=Spy(), pending_money=0)
    game.spend_feedback = SimpleNamespace(update=Spy())
    game.place_sell_feedback = SimpleNamespace(update=Spy())
    game.bomb_impacts = SimpleNamespace(update=Spy())
    game.hit_feedback = SimpleNamespace(update=Spy())
    game.death_feedback = SimpleNamespace(update=Spy())
    game._tick = Spy()
    return game


def test_update_game_forwards_input_motion_scaled_to_the_frame_time():
    game = make_updating_game()

    game._update_game(2 * TICK_MS)

    assert game.camera.update_with_mouse.calls == [((1, 2), pytest.approx(2.0))]
    assert len(game.mouse.update.calls) == 1
    assert game.tower_controller.update_cursor.calls == [((1, 2),)]
    assert game.hud_slide.update.calls == [(pytest.approx(2 * TICK_MS),)]
    assert game.hud.update.calls == [(pytest.approx(2 * TICK_MS),)]  # the money flash
    assert game.hit_feedback.update.calls == [(pytest.approx(2 * TICK_MS),)]
    assert game.death_feedback.update.calls == [(pytest.approx(2 * TICK_MS),)]


def test_update_game_runs_one_tick_per_tick_ms_of_frame_time():
    game = make_updating_game()

    game._update_game(3 * TICK_MS + 1)

    assert len(game._tick.calls) == 3


def test_update_game_carries_leftover_time_into_the_next_frame():
    """At 60 fps a frame is ~2.75 ticks long: the fractional remainder
    must accumulate rather than be dropped, or the game would run slow."""
    game = make_updating_game()

    for _ in range(4):
        game._update_game(TICK_MS * 0.8)  # 3.2 ticks in total

    assert len(game._tick.calls) == 3


def test_simulated_ticks_per_second_do_not_depend_on_the_frame_rate():
    for fps in (30, 60, 144, 240):
        game = make_updating_game()
        for _ in range(fps):
            game._update_game(1000 / fps)
        assert len(game._tick.calls) in (164, 165), fps


def test_tick_advances_game_time_before_updating_towers_and_enemies():
    game = make_game()
    order = []
    game.game_state.is_started = True
    game._update_towers = lambda: order.append(("towers", game.game_state.time_ms))
    game._update_enemies = lambda: order.append(("enemies", game.game_state.time_ms))

    game._tick()

    assert order == [
        ("towers", pytest.approx(TICK_MS)),
        ("enemies", pytest.approx(TICK_MS)),
    ]


def test_time_ms_reads_from_game_state():
    game = make_game()
    game.game_state.time_ms = 1234.5
    assert game.time_ms == 1234.5


def test_show_path_entrance_centers_the_camera_on_the_spawn_point():
    game = make_game()
    game.camera = SimpleNamespace(center_on=Spy())
    spawn = pygame.math.Vector2(2624, 0)
    game.tilemap = SimpleNamespace(waypoints=[spawn, pygame.math.Vector2(2624, 576)])

    game._show_path_entrance()

    assert game.camera.center_on.calls == [(spawn,)]


class FakeBullet:
    def __init__(self):
        self.updated_with = None

    def update(self, ctx):
        self.updated_with = ctx


class FakeTower:
    def __init__(self, *, removed=False, blocking_pos=None):
        self._removed = removed
        self._blocking_pos = blocking_pos
        self.bullets = [FakeBullet()]
        self.update_calls = []

    def should_remove(self):
        return self._removed

    def update(self, game_state, enemies, enemy_grid=None):
        self.update_calls.append((game_state, enemies))

    def get_blocking_position(self):
        return self._blocking_pos


def test_update_towers_drops_removed_towers_and_collects_blocking_positions():
    game = make_game()
    keep = FakeTower(blocking_pos=(1, 2))
    drop = FakeTower(removed=True)
    game.towers = [keep, drop]
    game.tower_controller = SimpleNamespace(tower_positions=None)
    game.game_state.is_started = True

    game._update_towers()

    assert game.towers == [keep]
    assert keep.update_calls == [(game.game_state, game.enemies)]
    assert game.tower_controller.tower_positions == {(1, 2)}
    assert keep.bullets[0].updated_with is game


def test_update_towers_only_advances_bullets_while_the_game_is_started():
    game = make_game()
    tower = FakeTower()
    game.towers = [tower]
    game.tower_controller = SimpleNamespace(tower_positions=None)
    game.game_state.is_started = False

    game._update_towers()

    assert tower.bullets[0].updated_with is None


class FakeEnemy:
    is_flying = False

    def __init__(self, *, at_end=False, damage=5):
        self._at_end = at_end
        self.damage = damage
        self.moved_with = None

    def reached_end(self):
        return self._at_end

    def move(self, speed):
        self.moved_with = speed


def test_update_enemies_removes_one_that_reached_the_end_and_deducts_a_life():
    game = make_game()
    enemy = FakeEnemy(at_end=True, damage=7)
    game.enemies = [enemy]
    game.game_state.lives = 10

    game._update_enemies()

    assert game.enemies == []
    assert game.game_state.lives == 3
    assert game.life_lost_feedback.lives_lost.calls == [(7,)]


def test_update_enemies_triggers_game_over_when_lives_reach_zero():
    game = make_game()
    game.game_state.lives = 5
    game.enemies = [FakeEnemy(at_end=True, damage=5)]
    game.save_store = SimpleNamespace(delete=Spy())
    game._trigger_game_over = Spy()

    game._update_enemies()

    assert game.game_state.lives == 0
    assert len(game.save_store.delete.calls) == 1
    assert game.life_lost_feedback.lives_lost.calls == []  # game over instead
    assert len(game._trigger_game_over.calls) == 1


def test_update_enemies_does_not_move_while_paused():
    game = make_game()
    game.game_state.is_started = False
    enemy = FakeEnemy(at_end=False)
    game.enemies = [enemy]

    game._update_enemies()

    assert enemy.moved_with is None


def test_update_enemies_moves_at_game_speed_while_started():
    game = make_game()
    game.game_state.is_started = True
    game.game_state.speed = 2
    enemy = FakeEnemy(at_end=False)
    game.enemies = [enemy]

    game._update_enemies()

    assert enemy.moved_with == 2


# ── event dispatch ───────────────────────────────────────────────────────────


def test_handle_event_dispatches_to_the_current_panels_handler():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.mouse = SimpleNamespace(position=(0, 0))
    game.menu_controllers = {}
    handler = Spy()
    game.handlers = {"game": handler}
    event = pygame.event.Event(pygame.MOUSEMOTION, pos=(0, 0))

    game.handle_event(event)

    assert handler.calls == [(event,)]


def test_handle_event_music_toggle_button_click_toggles_music():
    game = make_game()
    button = FakeGuiObject()
    button.active = True  # shown (a hidden button is never activated)
    game.panel_manager["main_menu"] = FakePanel(music_toggle_button=button)
    game.panel_manager.current_panel = "main_menu"
    game.mouse = SimpleNamespace(position=(5, 5))
    game.menu_controllers = {}
    game.handlers = {}
    game.click_sound_path = "assets/sfx/click.ogg"
    game.audio = SimpleNamespace(play_sfx=Spy())
    game._toggle_music = Spy()
    toggle = game.panel_manager["main_menu"]["music_toggle_button"]
    toggle.is_clicked = lambda event, pos: True

    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1))

    assert len(game._toggle_music.calls) == 1


def test_handle_event_on_the_game_panel_has_no_music_toggle_to_check():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.mouse = SimpleNamespace(position=(5, 5))
    game.menu_controllers = {}
    game.handlers = {}
    game._toggle_music = Spy()

    game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1))

    assert "music_toggle_button" not in game.panel_manager["game"]
    assert game._toggle_music.calls == []


# ── draw dispatch ────────────────────────────────────────────────────────────


def test_draw_on_the_game_panel_calls_draw_game_and_shortcuts():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.window = pygame.Surface((100, 100))
    game._draw_game = Spy()
    game.placement_overlay = SimpleNamespace(draw_shortcuts=Spy())
    game.hud_slide = SimpleNamespace(shifted=contextlib.nullcontext)
    game._draw_kill_coins = Spy()

    game.draw()

    assert len(game._draw_game.calls) == 1
    assert len(game.placement_overlay.draw_shortcuts.calls) == 1
    assert len(game._draw_kill_coins.calls) == 1


def test_draw_on_a_menu_panel_draws_the_menu_demo_and_overlay():
    game = make_game()
    game.panel_manager.current_panel = "main_menu"
    game.window = pygame.Surface((100, 100))
    game.menu_demo = SimpleNamespace(draw=Spy())
    game.menu_overlay = pygame.Surface((100, 100), pygame.SRCALPHA)
    game.version_label = SimpleNamespace(draw=Spy())

    game.draw()

    assert len(game.menu_demo.draw.calls) == 1
    assert len(game.version_label.draw.calls) == 1  # after the panels


# ── exit flow ────────────────────────────────────────────────────────────────


def test_on_exit_request_from_main_menu_exits():
    game = make_game()
    game.panel_manager.current_panel = "main_menu"
    game.exit = Spy()

    game.on_exit_request()

    assert len(game.exit.calls) == 1


def test_on_exit_request_from_settings_saves_and_returns_to_menu():
    game = make_game()
    game.panel_manager.current_panel = "settings"
    game.save_settings = Spy()

    game.on_exit_request()

    assert len(game.save_settings.calls) == 1
    assert game.panel_manager.current_panel == "main_menu"


def test_on_exit_request_from_game_opens_the_pause_menu():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.game_state.is_started = True
    game._save_game = Spy()

    game.on_exit_request()

    assert game.pause_panel.is_open
    assert game.game_state.is_started is False
    assert game._save_game.calls == []
    assert game.panel_manager.current_panel == "game"


def test_on_exit_request_with_the_pause_menu_open_closes_it_and_resumes():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.game_state.is_started = True
    game.on_exit_request()

    game.on_exit_request()

    assert not game.pause_panel.is_open
    assert game.game_state.is_started is True


def test_on_exit_request_from_settings_opened_in_a_run_returns_to_it():
    game = make_game()
    game.panel_manager.current_panel = "settings"
    game.settings_screen.return_panel = "game"
    game.save_settings = Spy()

    game.on_exit_request()

    assert len(game.save_settings.calls) == 1
    assert game.panel_manager.current_panel == "game"
    assert game.settings_screen.return_panel == "main_menu"


def test_on_exit_request_with_the_victory_popup_open_saves_and_leaves():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.victory_panel.open()
    game._save_game = Spy()

    game.on_exit_request()

    assert not game.pause_panel.is_open
    assert len(game._save_game.calls) == 1
    assert game.panel_manager.current_panel == "main_menu"
    assert game.victory_panel.is_open  # Esc leaves it open: Continue closes it later
    assert game.game_state.is_started is False


def test_on_exit_request_from_game_skips_saving_after_a_lost_run():
    game = make_game()
    game.panel_manager.current_panel = "game"
    game.game_over_panel.open()
    game._save_game = Spy()

    game.on_exit_request()

    assert game._save_game.calls == []
    assert game.panel_manager.current_panel == "main_menu"
    assert game.game_over_panel.is_open


def test_exit_saves_settings_before_delegating_to_the_base_application(monkeypatch):
    game = make_game()
    game.save_settings = Spy()
    base_exit = Spy()
    monkeypatch.setattr(Application, "exit", lambda self: base_exit())

    game.exit()

    assert len(game.save_settings.calls) == 1
    assert len(base_exit.calls) == 1


# ── wave manager init ────────────────────────────────────────────────────────


def test_init_wave_manager_raises_without_any_waypoints():
    game = make_game(tilemap=SimpleNamespace(waypoints=[]))

    with pytest.raises(RuntimeError):
        game._init_wave_manager()


def test_init_wave_manager_builds_a_real_wave_manager(assets):
    from pygame.math import Vector2

    path = [Vector2(0, 0), Vector2(1, 1)]
    tilemap = SimpleNamespace(waypoints=path, route_for=lambda flying: path)
    game = make_game(tilemap=tilemap, assets=assets)

    game._init_wave_manager()

    assert game.wave_manager is not None
