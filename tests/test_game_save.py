"""GameSaveMixin -- same fake-subclass approach as test_game_events.py:
FakeGame subclasses GameSaveMixin directly so _load_game()/_start_new_game()
(which call _sync_game_ui(), also defined on this mixin) resolve normally,
and only the methods Game/Application/GameEventsMixin would otherwise
provide (_init_wave_manager, _open_victory_if_won, ...) are stubbed."""

import logging
from types import SimpleNamespace

import pytest
from pygame.math import Vector2

from app.game_save import GameSaveMixin
from app.save_slots import SlotState, SlotSummary
from domain.game_state import GameState
from gameplay.combat.enemy import Enemy
from gameplay.combat.tank import Tank
from gameplay.combat.wave_manager import WaveManager
from gameplay.flight_line import FlightLine
from gameplay.towers import TowerFactory
from util.config_loader import load_air_strike_config

MAP_WIDTH = 3008
WAYPOINTS = [Vector2(0, 0), Vector2(100, 0), Vector2(100, 100)]


class FakeSaveStore:
    def __init__(self, data=None):
        self._data = data
        self.saved = None
        self.deleted = False

    def exists(self) -> bool:
        return self._data is not None

    def load(self):
        return self._data

    def save(self, data) -> None:
        self.saved = data
        self._data = data

    def delete(self) -> None:
        self.deleted = True
        self._data = None


class FakeButton:
    def __init__(self):
        self.state = "unset"

    def set_state(self, state) -> None:
        self.state = state


class FakeHud:
    def __init__(self):
        self.refreshed = False

    def refresh(self) -> None:
        self.refreshed = True


class FakeOverlayPanel:
    def __init__(self, *, is_open=False):
        self.is_open = is_open

    def close(self) -> None:
        self.is_open = False


class FakePanelManager(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_panel = None


def make_game_panel():
    return {
        "start_pause_button_icon": FakeButton(),
        "speed_toggle_button": FakeButton(),
    }


class FakeGame(GameSaveMixin):
    # No shots in flight: what the save asks BattleSimulation for.
    orphan_tower_shots: tuple = ()
    orphan_tank_shells: tuple = ()

    def __init__(
        self,
        tower_config,
        assets,
        *,
        saved_data=None,
        money=500,
        lives=10,
        buildable_grid=None,
    ):
        self.save_store = FakeSaveStore(saved_data)
        self.game_state = GameState(start_money=money, start_lives=lives)
        self.towers: list = []
        self.enemies: list = []
        self.tower_config = tower_config
        self.assets = assets
        self.audio = None
        self.strike_config = load_air_strike_config()
        if buildable_grid is None:
            buildable_grid = [[True] * 20 for _ in range(20)]
        self.tilemap = SimpleNamespace(
            map_width=MAP_WIDTH,
            map_height=MAP_WIDTH,
            waypoints=WAYPOINTS,
            buildable_grid=buildable_grid,
            # no obstacles, so nothing is ever cleared
            cleared_to_save=lambda: [],
            restore_cleared=lambda saved: None,
            restore_obstacles=lambda: None,
        )
        self.wave_manager = WaveManager(WAYPOINTS, assets)
        self._starting_money = money
        self._starting_lives = lives
        # Deliberately "dirty" (open) so tests can observe them being closed.
        self.victory_panel = FakeOverlayPanel(is_open=True)
        self.game_over_panel = FakeOverlayPanel(is_open=True)
        self.tower_controller = SimpleNamespace(buying_tower_type=1)
        self.spend_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("spend_feedback.clear")
        )
        self.panel_manager = FakePanelManager({"game": make_game_panel()})
        self.hud = FakeHud()
        self.calls: list = []
        self.kill_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("kill_feedback.clear")
        )
        self.place_sell_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("place_sell_feedback.clear")
        )
        self.bomb_impacts = SimpleNamespace(
            clear=lambda: self.calls.append("bomb_impacts.clear")
        )
        self.hit_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("hit_feedback.clear")
        )
        self.death_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("death_feedback.clear")
        )
        self.shot_smoke = SimpleNamespace(
            clear=lambda: self.calls.append("shot_smoke.clear")
        )
        self.life_lost_feedback = SimpleNamespace(
            clear=lambda: self.calls.append("life_lost_feedback.clear")
        )
        self.path_arrows = SimpleNamespace(
            reset=lambda: self.calls.append("path_arrows.reset")
        )
        self.flight_arrows = SimpleNamespace(
            set_routes=lambda routes: self.calls.append("flight_arrows.set_routes"),
            reset=lambda: self.calls.append("flight_arrows.reset"),
        )
        self._pick_flight_line()

    def _pick_flight_line(self) -> None:
        self.game_state.flight_line = FlightLine(
            (0, 9), (MAP_WIDTH, 9), (MAP_WIDTH,) * 2
        )

    def _init_wave_manager(self) -> None:
        self.calls.append("_init_wave_manager")

    def _open_victory_if_won(self) -> bool:
        self.calls.append("_open_victory_if_won")
        return False

    def _show_path_entrance(self) -> None:
        self.calls.append("_show_path_entrance")

    def _reset_skill(self) -> None:
        self.calls.append("_reset_skill")

    def _reset_area(self) -> None:
        self.calls.append("_reset_area")

    def _clear_orphan_shots(self) -> None:
        self.calls.append("_clear_orphan_shots")

    def _refresh_auto_pause_button(self) -> None:
        self.calls.append("_refresh_auto_pause_button")

    def _refresh_keep_placing_button(self) -> None:
        self.calls.append("_refresh_keep_placing_button")


def make_tower(
    tower_config,
    assets,
    *,
    tower_type=1,
    row=0,
    col=0,
    level=1,
    hp=None,
    position=(64.0, 64.0),
):
    tower = TowerFactory.create(
        tower_type, row, col, tower_config, assets, audio=None, map_width=MAP_WIDTH
    )
    tower.level = level
    if hp is not None:
        tower.hp = hp
    tower.position = Vector2(position)
    return tower


# ── has_saved_game ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ([SlotState.EMPTY] * 3, False),
        ([SlotState.EMPTY, SlotState.EMPTY, SlotState.USED], True),
        ([SlotState.BROKEN, SlotState.EMPTY, SlotState.EMPTY], True),
    ],
)
def test_has_saved_game_is_true_for_any_slot_with_a_file(
    tower_config, assets, states, expected
):
    game = FakeGame(tower_config, assets)
    summaries = [SlotSummary(n, state) for n, state in enumerate(states, start=1)]
    game.save_slots = SimpleNamespace(summaries=lambda: summaries)
    assert game._has_saved_game() is expected


# ── save ─────────────────────────────────────────────────────────────────────


def test_save_game_captures_state_towers_and_enemies(tower_config, assets):
    game = FakeGame(tower_config, assets)
    game.game_state.money = 777
    game.game_state.level = 3
    tower = make_tower(tower_config, assets, tower_type=1, row=2, col=3, hp=40)
    game.towers.append(tower)
    enemy = Enemy(9, 1, level=1, waypoints=WAYPOINTS, assets=assets)
    game.enemies.append(enemy)

    game._save_game()

    saved = game.save_store.saved
    assert saved["game_state"]["money"] == 777
    assert saved["game_state"]["level"] == 3
    assert saved["towers"] == [
        {
            "tower_type": tower.tower_type,
            "row": 2,
            "col": 3,
            "level": 1,
            "hp": 40,
            "kills": 0,
            "money_earned": 0,
            "position": [tower.position.x, tower.position.y],
        }
    ]
    assert saved["enemies"][0]["id"] == 9
    assert saved["enemies"][0]["enemy_type"] == 1
    assert saved["enemies"][0]["hp"] == enemy.hp
    assert saved["wave_manager"]["current_level"] == game.wave_manager._current_level


# ── load: no saved data falls back to a new game ────────────────────────────


def test_load_game_with_no_saved_data_starts_a_new_game(tower_config, assets):
    game = FakeGame(tower_config, assets, saved_data=None, money=250, lives=5)
    game.towers.append(make_tower(tower_config, assets))

    game._load_game()

    assert "_init_wave_manager" in game.calls
    assert game.towers == []
    assert game.game_state.money == 250
    assert game.panel_manager.current_panel == "game"


# ── load: restoring a real save ──────────────────────────────────────────────


def make_saved_blob(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2, row=1, col=1, level=2, hp=77)
    return {
        "game_state": {
            "money": 999,
            "lives": 3,
            "level": 4,
            "speed": 2,
            "is_started": True,
            "plane_level": 2,
            "has_won": False,
        },
        "towers": [
            {
                "tower_type": tower.tower_type,
                "row": tower.row,
                "col": tower.col,
                "level": 2,
                "hp": 77,
                "position": [200.0, 300.0],
            }
        ],
        "enemies": [
            {
                "id": 1,
                "enemy_type": 1,
                "position": [50.0, 0.0],
                "hp": 30,
                "waypoint_index": 1,
            },
            {
                "id": 2,
                "enemy_type": 5,
                "position": [100.0, 50.0],
                "hp": 60,
                "waypoint_index": 2,
            },  # 5 -> Tank
        ],
        "wave_manager": {
            "current_level": 4,
            "spawn_queue": [1, 1, 2],
            "queue_index": 1,
            "spawn_interval_ms": 500,
            "level_finish_pending": True,
            "count_all_time": 12,
        },
    }


def test_load_game_restores_full_state(tower_config, assets):
    saved = make_saved_blob(tower_config, assets)
    game = FakeGame(tower_config, assets, saved_data=saved)

    game._load_game()

    gs = game.game_state
    assert (gs.money, gs.lives, gs.level, gs.speed) == (999, 3, 4, 2)
    assert gs.is_started is True
    assert gs.plane_level == 4  # the old upgrade: Bombs at the top
    assert gs.selected_tower is None

    assert len(game.towers) == 1
    restored_tower = game.towers[0]
    assert restored_tower.level == 2
    assert restored_tower.hp == 77
    assert restored_tower.position == Vector2(200.0, 300.0)
    assert restored_tower.rect.center == (200, 300)

    assert len(game.enemies) == 2
    assert isinstance(game.enemies[0], Enemy) and not isinstance(game.enemies[0], Tank)
    assert isinstance(game.enemies[1], Tank)
    assert game.enemies[0].hp == 30
    assert game.enemies[1].waypoint_index == 2

    assert game.wave_manager._current_level == 4
    assert game.wave_manager._spawn_queue == [1, 1, 2]
    assert game.wave_manager._queue_index == 1
    assert (
        game.wave_manager._level_finish_time is not None
    )  # pending -> rebased to "now"

    assert not game.victory_panel.is_open
    assert not game.game_over_panel.is_open
    assert game.tower_controller.buying_tower_type == 0
    assert game.panel_manager.current_panel == "game"
    assert game.hud.refreshed is True
    assert "kill_feedback.clear" in game.calls
    assert "life_lost_feedback.clear" in game.calls
    assert "place_sell_feedback.clear" in game.calls
    assert "bomb_impacts.clear" in game.calls
    assert "hit_feedback.clear" in game.calls
    assert "death_feedback.clear" in game.calls


def test_load_game_asks_for_the_victory_popup_only_for_a_cleared_wave(
    tower_config, assets
):
    saved = {"game_state": {"money": 1}, "wave_manager": {}}
    game = FakeGame(tower_config, assets, saved_data=saved)

    game._load_game()
    assert "_open_victory_if_won" not in game.calls  # nothing was announced as cleared

    game = FakeGame(tower_config, assets, saved_data=saved)
    game.wave_manager.restore = lambda saved, game_state, enemies: setattr(
        game.wave_manager, "_clear_announced", True
    )
    game._load_game()
    # After the popups were closed, before the rest of the run starts.
    assert not game.victory_panel.is_open
    assert game.calls.index("_open_victory_if_won") < game.calls.index(
        "kill_feedback.clear"
    )


def test_a_new_game_never_asks_for_the_victory_popup(tower_config, assets):
    game = FakeGame(tower_config, assets)

    game._start_new_game()

    assert "_open_victory_if_won" not in game.calls


def test_load_and_new_game_share_the_start_of_a_run_in_the_same_order(
    tower_config, assets
):
    expected = [
        "kill_feedback.clear",
        "spend_feedback.clear",
        "place_sell_feedback.clear",
        "bomb_impacts.clear",
        "hit_feedback.clear",
        "death_feedback.clear",
        "shot_smoke.clear",
        "life_lost_feedback.clear",
        "path_arrows.reset",
        "flight_arrows.set_routes",
        "flight_arrows.reset",
    ]
    for start in ("_load_game", "_start_new_game"):
        game = FakeGame(
            tower_config, assets, saved_data={"game_state": {}, "wave_manager": {}}
        )
        getattr(game, start)()
        first = game.calls.index(expected[0])
        assert game.calls[first : first + len(expected)] == expected
        # The run before's shots go first: a load then puts the saved ones in.
        assert game.calls[0] == "_clear_orphan_shots"
        assert game.calls[-1] == "_show_path_entrance"
        assert game.panel_manager.current_panel == "game"
        assert game.tower_controller.buying_tower_type == 0
        assert not game.victory_panel.is_open and not game.game_over_panel.is_open


def test_restore_towers_only_reloads_the_image_above_level_one(tower_config, assets):
    game = FakeGame(tower_config, assets)
    level1 = {
        "tower_type": 1,
        "row": 0,
        "col": 0,
        "level": 1,
        "hp": 50,
        "position": [0.0, 0.0],
    }
    level2 = {
        "tower_type": 2,
        "row": 1,
        "col": 1,
        "level": 2,
        "hp": 100,
        "position": [64.0, 64.0],
    }

    game._restore_towers([level1, level2])

    assert len(game.towers) == 2
    assert game.towers[0].level == 1
    assert game.towers[1].level == 2  # .load() ran without raising


def test_restore_enemies_handles_an_enemy_already_at_the_end(tower_config, assets):
    game = FakeGame(tower_config, assets)
    past_end_index = len(WAYPOINTS)  # reached_end() is waypoint_index >= len(waypoints)
    saved = [
        {
            "id": 1,
            "enemy_type": 1,
            "position": [100.0, 100.0],
            "hp": 1,
            "waypoint_index": past_end_index,
        }
    ]

    game._restore_enemies(saved)

    assert len(game.enemies) == 1
    assert game.enemies[0].reached_end()  # no _face_toward() crash on an at-end enemy


def test_restore_wave_manager_rebases_timestamps_to_now(tower_config, assets):
    game = FakeGame(tower_config, assets)
    game.game_state.time_ms = 5000

    game.wave_manager.restore(
        {
            "current_level": 2,
            "spawn_queue": [],
            "queue_index": 0,
            "spawn_interval_ms": 800,
            "level_finish_pending": False,
            "count_all_time": 7,
        },
        game.game_state,
        game.enemies,
    )

    assert game.wave_manager._last_spawn_time == 5000
    assert game.wave_manager._level_finish_time is None
    assert game.wave_manager._count_all_time == 7


# ── start new game ───────────────────────────────────────────────────────────


def test_start_new_game_resets_everything_to_starting_values(tower_config, assets):
    game = FakeGame(tower_config, assets, money=300, lives=4)
    game.game_state.money = 0
    game.game_state.lives = 0
    game.game_state.level = 9
    game.game_state.has_won = True
    game.towers.append(make_tower(tower_config, assets))
    game.enemies.append(Enemy(1, 1, level=1, waypoints=WAYPOINTS, assets=assets))

    game._start_new_game()

    gs = game.game_state
    assert (gs.money, gs.lives, gs.level, gs.speed) == (300, 4, 1, 1)
    assert gs.is_started is False
    assert gs.has_won is False
    assert game.towers == []
    assert game.enemies == []
    assert "_init_wave_manager" in game.calls
    assert not game.victory_panel.is_open
    assert not game.game_over_panel.is_open
    assert game.tower_controller.buying_tower_type == 0
    assert game.panel_manager.current_panel == "game"
    assert game.hud.refreshed is True
    assert "kill_feedback.clear" in game.calls
    assert "life_lost_feedback.clear" in game.calls
    assert "place_sell_feedback.clear" in game.calls
    assert "bomb_impacts.clear" in game.calls
    assert "hit_feedback.clear" in game.calls
    assert "death_feedback.clear" in game.calls


# ── sync UI ──────────────────────────────────────────────────────────────────


def test_sync_game_ui_reflects_started_and_speed_and_plane_state(tower_config, assets):
    game = FakeGame(tower_config, assets)
    game.game_state.is_started = True
    game.game_state.speed = 4
    game.game_state.plane_level = 2

    game._sync_game_ui()

    panel = game.panel_manager["game"]
    assert panel["start_pause_button_icon"].state == "pause"
    assert panel["speed_toggle_button"].state == "x4_active"
    assert "_refresh_keep_placing_button" in game.calls
    assert game.hud.refreshed is True


def test_sync_game_ui_reflects_paused_speed_1_and_no_plane_upgrade(
    tower_config, assets
):
    game = FakeGame(tower_config, assets)
    game.game_state.is_started = False
    game.game_state.speed = 1
    game.game_state.plane_level = 1

    game._sync_game_ui()

    panel = game.panel_manager["game"]
    assert panel["start_pause_button_icon"].state is None
    assert panel["speed_toggle_button"].state is None
    assert game.hud.refreshed is True  # the HUD shows the plane buy button's look


# ── test isolation ──────────────────────────────────────────────────────────


def test_tests_never_save_into_the_real_saves_folder(tmp_path):
    """conftest's saves_in_tmp: a SaveStore built with no directory, as
    Game() builds its own, lands in this test's temporary folder."""
    from pygamine import SaveStore

    store = SaveStore("save")
    store.save({"probe": 1})

    assert store.path.parent == tmp_path / "saves"
    assert store.path.is_file()


# ── tower kill/money record (tower info panel) ─────────────────────────────


def test_tower_kills_and_money_earned_survive_a_save_load_round_trip(
    tower_config, assets
):
    game = FakeGame(tower_config, assets)
    tower = make_tower(tower_config, assets, tower_type=2, row=2, col=3)
    tower.kills = 12
    tower.money_earned = 345
    game.towers.append(tower)
    game._save_game()

    loaded = FakeGame(tower_config, assets, saved_data=game.save_store.saved)
    loaded._load_game()

    restored = loaded.towers[0]
    assert (restored.kills, restored.money_earned) == (12, 345)


def test_an_old_save_without_a_tower_record_loads_with_zeros(tower_config, assets):
    old_tower = {
        "tower_type": 2,
        "row": 2,
        "col": 3,
        "level": 1,
        "hp": 80,
        "position": [224.0, 160.0],
    }
    game = FakeGame(
        tower_config, assets, saved_data={"game_state": {}, "towers": [old_tower]}
    )

    game._load_game()

    assert (game.towers[0].kills, game.towers[0].money_earned) == (0, 0)


# ── towers on cells the map now blocks ───────────────────────────────────────


def saved_tower(tower_config, assets, **kwargs):
    tower = make_tower(tower_config, assets, **kwargs)
    return {
        "tower_type": tower.tower_type,
        "row": tower.row,
        "col": tower.col,
        "level": tower.level,
        "hp": tower.hp,
        "position": [tower.position.x, tower.position.y],
    }


def test_load_refunds_and_removes_a_ground_tower_on_a_blocked_cell(
    tower_config, assets, caplog
):
    grid = [[True] * 20 for _ in range(20)]
    grid[3][4] = False
    blocked = saved_tower(tower_config, assets, tower_type=2, level=3, row=3, col=4)
    free = saved_tower(tower_config, assets, tower_type=2, level=3, row=3, col=5)
    spent = make_tower(tower_config, assets, tower_type=2, level=3).spent
    assert spent > make_tower(tower_config, assets, tower_type=2, level=3).sell_price
    game = FakeGame(
        tower_config,
        assets,
        saved_data={
            "game_state": {"money": 100},
            "towers": [blocked, free],
        },
        buildable_grid=grid,
    )

    with caplog.at_level(logging.WARNING, logger="app.game_save"):
        game._load_game()

    assert [(t.row, t.col) for t in game.towers] == [(3, 5)]
    assert game.game_state.money == 100 + spent
    assert [r.getMessage() for r in caplog.records] == [
        f"Removed 1 saved tower(s) standing on cells the map now blocks "
        f"and refunded {spent} coins in full."
    ]


def test_load_keeps_ground_towers_on_free_cells_and_logs_nothing(
    tower_config, assets, caplog
):
    saved = saved_tower(tower_config, assets, tower_type=1, row=3, col=4)
    game = FakeGame(
        tower_config,
        assets,
        saved_data={"game_state": {"money": 100}, "towers": [saved]},
    )

    with caplog.at_level(logging.WARNING, logger="app.game_save"):
        game._load_game()

    assert len(game.towers) == 1
    assert game.game_state.money == 100
    assert caplog.records == []


def test_load_never_removes_a_plane_even_over_a_blocked_cell(tower_config, assets):
    saved = saved_tower(tower_config, assets, tower_type=4, row=3, col=4)
    game = FakeGame(
        tower_config,
        assets,
        saved_data={"game_state": {"money": 100}, "towers": [saved]},
        buildable_grid=[[False] * 20 for _ in range(20)],
    )

    game._load_game()

    assert len(game.towers) == 1
    assert game.game_state.money == 100
