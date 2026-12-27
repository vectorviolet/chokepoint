import logging

from app.game_events import SPEED_BUTTON_STATES
from gameplay.combat.enemy_factory import create_enemy
from gameplay.towers import TowerFactory

logger = logging.getLogger(__name__)


class GameSaveMixin:
    """Mid-game snapshot/restore via the shared SaveStore -- lets a player
    leave the game panel and Continue exactly where they left off: enemy
    positions/HP/path progress, tower positions/levels/HP, wave-in-progress
    state, and the economy (money/lives/level/speed).

    Deliberately excludes in-flight bullets/projectiles/muzzle-flashes: they
    live a fraction of a second, hold direct object references to their
    tower/enemy target (not stable ids), and reconstructing them would need
    an id->object remap for a save that's invisible again one frame after
    load. Towers/enemies just resume firing/aiming fresh next frame.

    The classes that own the data write and read it: `GameState`, `BaseTower`,
    `Enemy` and `WaveManager` each have `to_save()` (the dict that goes into
    the file) and `restore(saved)`. This mixin only orchestrates: the order
    (game state, towers, enemies, then the wave manager, which reads both),
    building each tower and enemy from its saved type and level, refunding a
    tower on a cell the map now blocks, and `_enter_run()`.
    """

    def _has_saved_game(self) -> bool:
        return self.save_store.exists()

    # ── save ─────────────────────────────────────────────────────────────────

    def _save_game(self) -> None:
        logger.info("Saving the run at wave %d", self.game_state.level)
        self.save_store.save(
            {
                "game_state": self.game_state.to_save(),
                "towers": [t.to_save() for t in self.towers],
                "enemies": [e.to_save() for e in self.enemies],
                "wave_manager": self.wave_manager.to_save(),
            }
        )

    # ── load ─────────────────────────────────────────────────────────────────

    def _load_game(self) -> None:
        data = self.save_store.load()
        if not data:
            logger.warning("There is no readable saved run; starting a new one")
            self._start_new_game()
            return

        self.game_state.restore(data.get("game_state", {}))
        self._restore_towers(data.get("towers", []))
        self._restore_enemies(data.get("enemies", []))
        self.wave_manager.restore(
            data.get("wave_manager", {}), self.game_state, self.enemies
        )
        self._log_run_start("loaded from the save")

        self._enter_run()

    def _restore_towers(self, saved: list) -> None:
        self.towers.clear()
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
            )
            if not tower.is_flying and not self._cell_is_buildable(
                grid, t["row"], t["col"]
            ):
                # A save from before the map blocked this cell (an obstacle):
                # the tower is dropped and everything spent on it comes back.
                self.game_state.increase_money(tower.spent)
                refunded += 1
                refunded_total += tower.spent
                continue
            tower.restore(t)
            self.towers.append(tower)
        if refunded:
            logger.warning(
                "Removed %d saved tower(s) standing on cells the map now blocks "
                "and refunded %d coins in full.",
                refunded,
                refunded_total,
            )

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
                self.tilemap.waypoints,
                self.assets,
            )
            enemy.restore(e)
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
        self.towers.clear()
        self.enemies.clear()
        self.game_state.reset(self._starting_money, self._starting_lives)
        self._init_wave_manager()
        self._log_run_start("new game")
        self._enter_run()

    def _enter_run(self) -> None:
        """What a loaded or a new run starts with: no popups, nothing being
        bought, no feedback or shots left from the run before, the HUD synced,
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
        self.kill_feedback.clear()
        self.spend_feedback.clear()
        self.place_sell_feedback.clear()
        self.bomb_impacts.clear()
        self.hit_feedback.clear()
        self.death_feedback.clear()
        self._clear_orphan_shots()  # shots in flight aren't saved
        self.life_lost_feedback.clear()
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
