from collections.abc import Callable
from typing import TYPE_CHECKING

from pygame.math import Vector2

from util.config_loader import load_plane_waves, load_wave_compositions
from gameplay.combat.enemy_factory import TANK_TYPES, create_enemy, flies
from domain.game_state import GameState, WaveDef

if TYPE_CHECKING:
    from gameplay.combat.enemy import Enemy

WAVE_COMPOSITIONS: dict[int, WaveDef] = load_wave_compositions()
PLANE_WAVES = load_plane_waves()


class WaveManager:
    """Handles enemy spawning and wave-transition timing."""

    SPAWN_INTERVAL_MS = 1000
    LEVEL_END_DELAY_MS = 5000
    MIN_ENDLESS_INTERVAL_MS = 400
    sends_planes = True  # the menu demo's waves have none

    def __init__(
        self,
        waypoints: list[Vector2],
        assets,
        flight_line: list[Vector2] | None = None,
    ) -> None:
        """`flight_line`: what the enemy planes fly along; None: straight from the
        first waypoint to the last."""
        if not waypoints:
            raise ValueError("WaveManager needs a non-empty waypoints list")
        self._waypoints = waypoints
        self._flight_line = flight_line or [waypoints[0], waypoints[-1]]
        self._assets = assets
        self._count_all_time: int = 0
        self._last_spawn_time: float = 0
        self._level_finish_time: float | None = None
        self._current_level: int = -1
        self._spawn_queue: list[int] = []  # flattened list of enemy types
        self._queue_index: int = 0
        self._spawn_interval_ms: int = self.SPAWN_INTERVAL_MS
        # Called once per wave, the moment it is cleared: its spawn queue
        # has run out and no enemy is left. The game's victory check and
        # auto-pause hang off it; the menu demo leaves it unset.
        self.on_wave_cleared: Callable[[], None] | None = None
        self._clear_announced: bool = False

    @property
    def spawned_count(self) -> int:
        """Enemies of the current wave spawned so far."""
        return self._queue_index

    @property
    def has_begun(self) -> bool:
        """Whether the run's first round has started (a saved run keeps it)."""
        return self._current_level != -1

    @property
    def wave_size(self) -> int:
        """Enemies in the current wave (0 before its first update)."""
        return len(self._spawn_queue)

    @property
    def first_planes_due(self) -> bool:
        """From the start of the wave before the first enemy planes until the first
        of them spawns: the time to show their route. A run saved by an older version
        in one of the later waves has a queue without planes, so for it the next
        wave's are the first."""
        level = self._current_level
        if not self.sends_planes or level < PLANE_WAVES.first_wave - 1:
            return False
        plane = PLANE_WAVES.enemy_type
        if level > PLANE_WAVES.first_wave:
            return plane not in self._spawn_queue
        return plane not in self._spawn_queue[: self._queue_index]

    def to_save(self) -> dict:
        """What a save file keeps of the wave in progress (the `wave_manager`
        entry). Timestamps aren't kept, only whether the wave end is pending."""
        return {
            "current_level": self._current_level,
            "spawn_queue": list(self._spawn_queue),
            "queue_index": self._queue_index,
            "spawn_interval_ms": self._spawn_interval_ms,
            "level_finish_pending": self._level_finish_time is not None,
            "count_all_time": self._count_all_time,
        }

    def restore(
        self, saved: dict, game_state: GameState, enemies: "list[Enemy]"
    ) -> None:
        """Loads a `to_save()` dict. `game_state` and `enemies` are already
        restored: the saved wave defaults to the state's level, and the clear
        rule reads the enemies."""
        self._current_level = saved.get("current_level", game_state.level)
        self._spawn_queue = saved.get("spawn_queue", [])
        self._queue_index = saved.get("queue_index", 0)
        self._spawn_interval_ms = saved.get("spawn_interval_ms", self.SPAWN_INTERVAL_MS)
        self._count_all_time = saved.get("count_all_time", 0)
        # Game time restarts from 0 with every process, so any saved timestamp
        # is meaningless after a restart -- rebase both to "now" rather than
        # restoring the literal saved values.
        now = game_state.time_ms
        self._last_spawn_time = now
        self._level_finish_time = now if saved.get("level_finish_pending") else None
        # A run saved after its wave was cleared continues paused at that
        # point already: the wave-cleared hook (auto-pause, and the victory
        # check, which Game._load_game makes itself) mustn't fire again for it.
        self._clear_announced = self._level_finish_time is not None and not enemies

    def _build_queue(self, level: int) -> None:
        wave = WAVE_COMPOSITIONS.get(level) or self._wave_for(level)
        self._spawn_queue = [
            enemy_type for enemy_type, count in wave.groups for _ in range(count)
        ]
        if self.sends_planes:
            self._spawn_queue = PLANE_WAVES.add_to(self._spawn_queue, level)
        self._spawn_interval_ms = self._interval_of(wave)
        self._queue_index = 0
        self._level_finish_time = None
        self._clear_announced = False

    def _interval_of(self, wave: WaveDef) -> int:
        """A wave's own spawn interval, which may be 0 (all at once), or the
        default when it gives none."""
        if wave.spawn_interval_ms is None:
            return self.SPAWN_INTERVAL_MS
        return wave.spawn_interval_ms

    def _wave_for(self, level: int) -> WaveDef:
        """Endless-mode waves past the last authored one: keep its mix and
        grow every group a little per wave, tanks half as fast, while the
        spawn interval tightens down to a floor. HP/reward keep scaling
        per level in Enemy, as for every wave."""
        last = max(WAVE_COMPOSITIONS)
        base = WAVE_COMPOSITIONS[last]
        extra = level - last
        groups = [
            (enemy_type, count + (extra // 2 if enemy_type in TANK_TYPES else extra))
            for enemy_type, count in base.groups
        ]
        interval = self._interval_of(base)
        return WaveDef(
            groups=groups,
            spawn_interval_ms=max(self.MIN_ENDLESS_INTERVAL_MS, interval - 10 * extra),
        )

    def update(self, enemies: list, game_state: GameState) -> None:
        if not game_state.is_started:
            return

        if game_state.level != self._current_level:
            self._current_level = game_state.level
            self._build_queue(game_state.level)

        now = game_state.time_ms

        if self._queue_index < len(self._spawn_queue):
            self._spawn_step(enemies, game_state, now)
        # `is not None`: 0 is a real time -- a run continued in a fresh
        # process restores its pending wave end at game time 0.
        elif self._level_finish_time is not None and not enemies:
            self._finish_wave_step(game_state, now)

    def _spawn_step(self, enemies: list, game_state: GameState, now: float) -> None:
        """Spawns the next enemy of the queue once the interval has passed."""
        if now - self._last_spawn_time < self._spawn_interval_ms:
            return
        enemy_type = self._spawn_queue[self._queue_index]
        self._queue_index += 1
        self._count_all_time += 1
        enemies.append(
            create_enemy(
                self._count_all_time,
                enemy_type,
                game_state.level,
                self._flight_line if flies(enemy_type) else self._waypoints,
                self._assets,
            )
        )
        self._last_spawn_time = now
        if self._queue_index == len(self._spawn_queue):
            self._level_finish_time = now

    def _finish_wave_step(self, game_state: GameState, now: float) -> None:
        """The wave's last enemy is gone: announces the clear once (the hook
        may pause the run, which holds the next wave until start), then moves
        on to the next wave after LEVEL_END_DELAY_MS."""
        if not self._clear_announced:
            self._clear_announced = True
            if self.on_wave_cleared is not None:
                self.on_wave_cleared()
            if not game_state.is_started:
                return  # paused by the hook: the next wave waits for start
        assert self._level_finish_time is not None  # update() checked it
        if now - self._level_finish_time >= self.LEVEL_END_DELAY_MS:
            game_state.advance_level()
