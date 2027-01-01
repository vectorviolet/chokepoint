import logging
from typing import TYPE_CHECKING, cast

from app.game_events import SPEED_BUTTON_STATES
from app.save_slots import SAVED_AT_KEY, SlotState, timestamp
from app.shot_save import restore_shots, shots_to_save
from gameplay.combat.enemy_factory import create_enemy, route_of
from gameplay.combat.tank import Tank
from gameplay.flight_line import FlightLine
from gameplay.towers import PlaneTower, TowerFactory

if TYPE_CHECKING:
    from app.game import Game

logger = logging.getLogger(__name__)


class GameSaveMixin:
    """Mid-game snapshot/restore via the active slot's SaveStore (app.save_slots) -- lets a player
    leave the game panel and Continue exactly where they left off: enemy
    positions/HP/path progress, tower positions/levels/HP, wave-in-progress
    state, the shots in flight, and the economy (money/lives/level/speed).

    Muzzle flashes aren't saved: they are cosmetic, and an instant hit's
    damage is dealt in the tick the flash appears, before any save.

    The classes that own the data write and read it: `GameState`, `BaseTower`,
    `Enemy`, `WaveManager` and the shots each have `to_save()` (the dict that
    goes into the file) and `restore(saved)`. This mixin only orchestrates: the
    order (game state, towers, enemies, the wave manager, which reads both,
    then the shots, which refer to towers and enemies: app.shot_save), building
    each tower and enemy from its saved type and level, refunding a tower on a
    cell the map now blocks, and `_enter_run()`.
    """

    def select_save_slot(self, slot: int) -> None:
        """The slot Continue loads from and the run is saved to (and deleted
        from when lost). Raises ValueError for a broken one."""
        self.save_store = self.save_slots.select(slot)

    def delete_save_slot(self, slot: int) -> None:
        try:
            self.save_slots.delete(slot)
        except OSError:
            logger.warning("Couldn't delete save slot %d", slot, exc_info=True)

    def _has_saved_game(self) -> bool:
        """Whether any slot has something in it, a broken file included."""
        return any(s.state is not SlotState.EMPTY for s in self.save_slots.summaries())

    # ── save ─────────────────────────────────────────────────────────────────

    def _save_game(self) -> None:
        logger.info("Saving the run at wave %d", self.game_state.level)
        data = {
            "game_state": self.game_state.to_save(),
            "towers": [t.to_save() for t in self.towers],
            "enemies": [e.to_save() for e in self.enemies],
            "wave_manager": self.wave_manager.to_save(),
            "flight_line": self.game_state.flight_line.to_save(),
        }
        cleared = self.tilemap.cleared_to_save()
        if cleared:  # no key at all without one
            data["cleared_obstacles"] = cleared
        strike = self.game_state.air_strike.to_save()
        if strike:  # no key at all for a run that never used the skill
            data["air_strike"] = strike
        shots = shots_to_save(cast("Game", self))
        if shots:  # no key at all without one
            data["shots"] = shots
        data[SAVED_AT_KEY] = timestamp()  # for the slot's line in the menu
        self.save_store.save(data)

    # ── load ─────────────────────────────────────────────────────────────────

    def _load_game(self) -> None:
        data = self.save_store.load()
        if not data:
            logger.warning("There is no readable saved run; starting a new one")
            self._start_new_game()
            return

        self._clear_orphan_shots()  # none left from the run before
        self.game_state.restore(data.get("game_state", {}))
        # Before the enemies: the planes among them fly it.
        self._restore_flight_line(data.get("flight_line"))
        # Before the towers: the planes' level is the skill's.
        self._restore_air_strike(data)
        # Before the towers: one on a cleared tile must not be refunded.
        self.tilemap.restore_cleared(data.get("cleared_obstacles"))
        towers = self._restore_towers(data.get("towers", []))
        self._restore_enemies(data.get("enemies", []))
        self.wave_manager.restore(
            data.get("wave_manager", {}), self.game_state, self.enemies
        )
        restore_shots(cast("Game", self), data.get("shots"), towers)
        self._log_run_start("loaded from the save")

        self._enter_run()

    def _restore_flight_line(self, saved) -> None:
        """A save from before the planes' line, or with a broken one, gets a new
        line, which the next save keeps."""
        size = (self.tilemap.map_width, self.tilemap.map_height)
        line = FlightLine.from_save(saved, size)
        if line is not None:
            self.game_state.flight_line = line
            return
        if saved is not None:
            logger.warning("Replaced a broken saved flight line: %r", saved)
        self._pick_flight_line()

    def _restore_air_strike(self, data: dict) -> None:
        """A save from before the skill that had bought the one-time plane
        upgrade (`plane_level` 2) has the skill unlocked with Bombs at its top;
        any other one has it locked."""
        state = self.game_state.air_strike
        saved = data.get("air_strike")
        state.restore(saved, self.strike_config)
        if saved is None and data.get("game_state", {}).get("plane_level") == 2:
            state.unlocked = True
            state.levels["bombs"] = self.strike_config.max_level("bombs")

    def _restore_towers(self, saved: list) -> list:
        """Returns the tower of each saved entry (None for one dropped), which
        is how the saved shots name towers."""
        self.towers.clear()
        by_entry: list = []
        refunded = 0
        refunded_total = 0
        grid = self.tilemap.buildable_grid
        for t in saved:
            tower = TowerFactory.create(
                t["tower_type"],
                t["row"],
                t["col"],
                self.tower_config,
                self.assets,
                self.audio,
                self.tilemap.map_width,
                level=t["level"],
                map_height=self.tilemap.map_height,
            )
            if isinstance(tower, PlaneTower):
                tower.record = self.game_state.air_strike
                tower.set_level(self.game_state.plane_level)
            if not tower.is_flying and not self._cell_is_buildable(
                grid, t["row"], t["col"]
            ):
                # A save from before the map blocked this cell (an obstacle):
                # the tower is dropped and everything spent on it comes back.
                self.game_state.increase_money(tower.spent)
                refunded += 1
                refunded_total += tower.spent
                by_entry.append(None)
                continue
            tower.restore(t)
            # Game time runs on across Continue in one session: without this
            # the tower would fire at once, its restored shot still flying.
            tower.start_reload(self.game_state.time_ms)
            self.towers.append(tower)
            by_entry.append(tower)
        if refunded:
            logger.warning(
                "Removed %d saved tower(s) standing on cells the map now blocks "
                "and refunded %d coins in full.",
                refunded,
                refunded_total,
            )
        return by_entry

    @staticmethod
    def _cell_is_buildable(grid: list[list[bool]], row: int, col: int) -> bool:
        return 0 <= row < len(grid) and 0 <= col < len(grid[row]) and grid[row][col]

    def _restore_enemies(self, saved: list) -> None:
        self.enemies.clear()
        for e in saved:
            enemy = create_enemy(
                e["id"],
                e["enemy_type"],
                self.game_state.level,
                route_of(e["enemy_type"], self.tilemap.waypoints, self.game_state),
                self.assets,
            )
            enemy.restore(e)
            if isinstance(enemy, Tank):
                enemy.start_reload(self.game_state.time_ms)
            self.enemies.append(enemy)

    def _log_run_start(self, how: str) -> None:
        state = self.game_state
        logger.info(
            "Run started (%s): wave %d, money %d, lives %d",
            how,
            state.level,
            state.money,
            state.lives,
        )

    # ── new game ─────────────────────────────────────────────────────────────

    def _start_new_game(self) -> None:
        self._clear_orphan_shots()
        self.towers.clear()
        self.enemies.clear()
        self.game_state.reset(self._starting_money, self._starting_lives)
        self.tilemap.restore_obstacles()
        self._pick_flight_line()
        self._init_wave_manager()
        self._log_run_start("new game")
        self._enter_run()

    def _enter_run(self) -> None:
        """What a loaded or a new run starts with: no popups, nothing being
        bought, no feedback left from the run before, the HUD synced,
        the camera on the path entrance and the game panel showing."""
        self.victory_panel.close()
        self.game_over_panel.close()
        if self.wave_manager._clear_announced:
            # Saved with its wave already cleared, so the wave-cleared hook
            # won't fire for it: if that was round WIN_WAVE and the run isn't
            # won yet (a save from before the popup moved to the clear), the
            # popup opens now, before the next round can start. (A new run's
            # wave manager has announced nothing.)
            self._open_victory_if_won()
        self.tower_controller.buying_tower_type = 0
        self._reset_skill()
        self._reset_area()
        self.kill_feedback.clear()
        self.spend_feedback.clear()
        self.place_sell_feedback.clear()
        self.bomb_impacts.clear()
        self.hit_feedback.clear()
        self.death_feedback.clear()
        self.shot_smoke.clear()
        self.life_lost_feedback.clear()
        self.path_arrows.reset()
        self.flight_arrows.set_routes([self.game_state.flight_line.points])
        self.flight_arrows.reset()
        self._sync_game_ui()
        self._show_path_entrance()
        self.panel_manager.current_panel = "game"

    # ── UI sync ──────────────────────────────────────────────────────────────

    def _sync_game_ui(self) -> None:
        """Re-applies button visual states derived from GameState that are
        normally set by the button-click handlers themselves (not via
        GameState listeners) -- needed after directly restoring/resetting
        state rather than clicking through it."""
        panel = self.panel_manager["game"]
        panel["start_pause_button_icon"].set_state(
            "pause" if self.game_state.is_started else None
        )
        panel["speed_toggle_button"].set_state(
            SPEED_BUTTON_STATES.get(self.game_state.speed)
        )
        self._refresh_auto_pause_button()
        self._refresh_keep_placing_button()
        self.hud.refresh()
