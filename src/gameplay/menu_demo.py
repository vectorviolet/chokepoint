"""The main menu's live background: a battle that plays itself.

A MenuDemo is a world of its own -- its own GameState, towers, enemies and
wave manager -- run by the same BattleSimulation as the real game, so it
always shows the current towers, enemies and effects. Nothing it does
reaches the player's game: it has no save store, its towers are silent and
it never runs out of lives.

Each run is random: towers of every type at random spots along the path,
pre-upgraded, starting at a mid-game wave with planes flying bombing runs.
A camera eases between whatever is happening. After a few waves, or once
the defense has been worn down, it fades to black and starts a new run.
"""

from __future__ import annotations

import math
import random

import pygame
from pygame import Rect
from pygame.math import Vector2

from domain.game_state import GameState, TowerConfig
from gameplay.battle import BattleSimulation
from gameplay.path_geometry import tiles_near_path
from ui.bomb_impact_feedback import BombImpactFeedback, ExplosionFrames
from ui.death_feedback import DeathFeedback
from ui.shot_smoke import ShotSmoke
from ui.hit_feedback import HitFeedback
from gameplay.combat.wave_manager import WaveManager
from pygamine import Camera
from gameplay.towers import GROUND_TOWER_TYPES, PLANE_TYPE, TowerFactory
from util.constants import TICK_MS, TILE_SIZE

START_LEVELS = (8, 16)  # a run starts at a random wave in this range
WAVES_PER_RUN = 3  # ...and is replaced after this many waves
TOWER_COUNT = (16, 22)
MIN_TOWERS_LEFT = 5  # fewer ground towers than this: start over
# Towers go on build tiles whose center is this far from the path (world px):
# close enough to reach it, never on it.
TOWER_PATH_DISTANCE = (0.9 * TILE_SIZE, 2.6 * TILE_SIZE)
PLANE_INTERVAL_MS = (5000, 11000)  # game time between bombing runs
PREWARM_MS = 9000  # game time simulated before a run is shown
# Denser than the real game's waves, so the screen stays busy: each wave's
# enemies are doubled and spawn twice as fast, and the real game's 5 s
# breather between waves (which would leave the screen empty) is cut short.
WAVE_SIZE_FACTOR = 2
SPAWN_INTERVAL_FACTOR = 0.5
MIN_SPAWN_INTERVAL_MS = 250
WAVE_GAP_MS = 1200

CAMERA_SMOOTHING_S = 1.6  # time constant of the camera's ease
CAMERA_MAX_SPEED = 220  # world px/s
CAMERA_RETARGET_S = (6.0, 10.0)
CLUSTER_RADIUS = 450  # enemies this close to the followed one count as its group
FADE_S = 0.6


class _SilentAudio:
    """Towers play their shot sounds through this: the demo stays quiet
    under the menu music."""

    def play_sfx(self, path) -> None:  # an SfxPlayer
        pass


class _DemoWaves(WaveManager):
    """The real waves, packed tighter (see WAVE_SIZE_FACTOR)."""

    LEVEL_END_DELAY_MS = WAVE_GAP_MS
    # Its towers stand along the road: nothing would shoot at a plane.
    sends_planes = False

    def _build_queue(self, level: int) -> None:
        super()._build_queue(level)
        self._spawn_queue = self._spawn_queue * WAVE_SIZE_FACTOR
        self._spawn_interval_ms = max(
            MIN_SPAWN_INTERVAL_MS, int(self._spawn_interval_ms * SPAWN_INTERVAL_FACTOR)
        )


class MenuDemo(BattleSimulation):
    def __init__(
        self,
        tilemap,
        assets,
        tower_config: TowerConfig,
        size: tuple[int, int],
        rng: random.Random | None = None,
        reduce_flashing: bool = False,
    ) -> None:
        self.tilemap = tilemap
        self._assets = assets
        self._tower_config = tower_config
        self._audio = _SilentAudio()
        # Explosions where the bombs land, silent like the rest of the demo.
        explosion_frames = ExplosionFrames(assets)  # bombs' and deaths'
        self.bomb_impacts: BombImpactFeedback = BombImpactFeedback(
            assets,
            play_sfx=None,
            frames=explosion_frames,
            reduce_flashing=reduce_flashing,
        )
        self._rng = rng or random.Random()
        # Hit flashes and sparks, as in the game (they have no sound). Their
        # own stream, seeded from the demo's: a seeded demo shows the same
        # sparks, and hits never shift the run's own random choices.
        self.hit_feedback: HitFeedback = HitFeedback(
            rng=random.Random(self._rng.random()), reduce_flashing=reduce_flashing
        )

        # Death explosions, silent like the bombs.
        self.death_feedback: DeathFeedback = DeathFeedback(
            play_sfx=None,
            frames=explosion_frames,
            reduce_flashing=reduce_flashing,
        )

        self.shot_smoke: ShotSmoke = ShotSmoke()

        self.view = Rect(0, 0, *size)
        self.camera = Camera(self.view, tilemap.map_width, tilemap.map_height)
        self._candidate_tiles = self._tiles_along_path()

        self._tick_backlog_ms = 0.0
        self._fade = 1.0  # black overlay opacity, 0..1
        self._fading_out = False
        self._start_run()

    # ── public ───────────────────────────────────────────────────────────────

    def resize(self, size: tuple[int, int]) -> None:
        self.view.update(0, 0, *size)
        self.camera.center_on(self._camera_pos)

    def update(self, frame_ms: float) -> None:
        """Advance by `frame_ms` of real time."""
        dt = frame_ms / 1000
        self.bomb_impacts.update(frame_ms)
        self.hit_feedback.update(frame_ms)
        self.death_feedback.update(frame_ms)
        if self._fading_out:
            self._fade = min(1.0, self._fade + dt / FADE_S)
            if self._fade >= 1.0:
                self._fading_out = False
                self._start_run()
            return
        self._fade = max(0.0, self._fade - dt / FADE_S)

        self._tick_backlog_ms += frame_ms
        while self._tick_backlog_ms >= TICK_MS:
            self._tick_backlog_ms -= TICK_MS
            self._tick()
        self._update_camera(dt)

        if self._run_is_over():
            self._fading_out = True

    def draw(self, surface: pygame.Surface) -> None:
        old_clip = surface.get_clip()
        surface.set_clip(self.view)
        self._draw_battle(surface, self.camera)
        surface.set_clip(old_clip)
        if self._fade > 0:
            veil = pygame.Surface(self.view.size)
            veil.set_alpha(round(255 * self._fade))
            surface.blit(veil, self.view.topleft)

    # ── simulation ────────────────────────────────────────────────────────────

    def _on_enemy_escaped(self, enemy) -> None:
        pass  # endless lives: the show goes on

    def _tick(self) -> None:
        super()._tick()
        if self.game_state.time_ms >= self._next_plane_at:
            self._launch_plane()

    def _run_is_over(self) -> bool:
        ground = len(self._working_ground_towers())
        return self.game_state.level >= self._last_level or ground < MIN_TOWERS_LEFT

    def _working_ground_towers(self) -> list:
        """The ground towers still fighting. Nobody repairs in the demo: its
        wrecks stay where they fell until the next run."""
        return [
            t
            for t in self.towers
            if t.tower_type in GROUND_TOWER_TYPES and not t.is_destroyed()
        ]

    # ── a new run ─────────────────────────────────────────────────────────────

    def _start_run(self) -> None:
        rng = self._rng
        self.game_state = GameState(start_money=0, start_lives=1)
        self.game_state.level = rng.randint(*START_LEVELS)
        self.game_state.plane_level = rng.choice(
            (1, self._tower_config.max_level(PLANE_TYPE))
        )
        self.game_state.is_started = True
        self._last_level = self.game_state.level + WAVES_PER_RUN
        self.towers = []
        self.enemies = []
        self._clear_orphan_shots()
        self.wave_manager = _DemoWaves(self.tilemap.waypoints, self._assets)
        self._place_towers()
        self._next_plane_at = rng.uniform(*PLANE_INTERVAL_MS) / 2

        # Open on a battle already under way, rather than on enemies
        # trickling in from the edge of the map.
        for _ in range(int(PREWARM_MS / TICK_MS)):
            self._tick()
        self.bomb_impacts.clear()  # bombs that landed while pre-warming
        self.hit_feedback.clear()  # and hits
        self.death_feedback.clear()  # and deaths
        self.shot_smoke.clear()  # and smoke, also the run before's

        self._camera_target = self._pick_camera_target()
        self._camera_pos = Vector2(self._target_position())
        self._retarget_in = rng.uniform(*CAMERA_RETARGET_S)
        self.camera.center_on(self._camera_pos)

    def _tiles_along_path(self) -> list[tuple[int, int]]:
        """Build tiles within reach of the enemy path."""
        return tiles_near_path(self.tilemap, *TOWER_PATH_DISTANCE)

    def _place_towers(self) -> None:
        rng = self._rng
        count = min(rng.randint(*TOWER_COUNT), len(self._candidate_tiles))
        for row, col in rng.sample(self._candidate_tiles, count):
            tower_type = rng.choice(GROUND_TOWER_TYPES)
            max_level = self._tower_config.max_levels[tower_type - 1]
            # Upgraded more often than not: a run is set mid-game.
            level = rng.choices(
                range(1, max_level + 1), weights=range(1, max_level + 1)
            )[0]
            self.towers.append(self._create_tower(tower_type, row, col, level))

    def _launch_plane(self) -> None:
        rng = self._rng
        self._next_plane_at = self.game_state.time_ms + rng.uniform(*PLANE_INTERVAL_MS)
        # Fly over the action: the row of an enemy (or of the path).
        if self.enemies:
            y = rng.choice(self.enemies).position.y
        else:
            y = rng.choice(self.tilemap.waypoints).y
        row = max(0, min(len(self.tilemap.buildable_grid) - 1, int(y // TILE_SIZE)))
        self.towers.append(self._create_tower(PLANE_TYPE, row, 0))

    def _create_tower(self, tower_type: int, row: int, col: int, level: int = 1):
        return TowerFactory.create(
            tower_type,
            row,
            col,
            self._tower_config,
            self._assets,
            self._audio,
            self.tilemap.map_width,
            level=level,
            map_height=self.tilemap.map_height,
        )

    # ── camera ────────────────────────────────────────────────────────────────

    def _pick_camera_target(self):
        """Something to look at: an enemy (the camera then frames its whole
        group), or a tower while no enemy is around."""
        rng = self._rng
        if self.enemies:
            return rng.choice(self.enemies)
        ground = self._working_ground_towers()
        if ground:
            return rng.choice(ground)
        return rng.choice(self.tilemap.waypoints)

    def _target_position(self) -> Vector2:
        target = self._camera_target
        if target in self.enemies:
            # The middle of its group, so the whole fight is in frame.
            group = [
                e.position
                for e in self.enemies
                if e.position.distance_to(target.position) <= CLUSTER_RADIUS
            ]
            return sum(group, Vector2()) / len(group)
        return target.position if hasattr(target, "position") else target

    def _update_camera(self, dt: float) -> None:
        self._retarget_in -= dt
        target_gone = (
            self._camera_target not in self.enemies
            and self._camera_target not in self.towers
            and not isinstance(self._camera_target, Vector2)
        )
        if self._retarget_in <= 0 or target_gone:
            self._camera_target = self._pick_camera_target()
            self._retarget_in = self._rng.uniform(*CAMERA_RETARGET_S)

        # Ease toward the target, never faster than CAMERA_MAX_SPEED.
        to_target = Vector2(self._target_position()) - self._camera_pos
        step = to_target * (1 - math.exp(-dt / CAMERA_SMOOTHING_S))
        max_step = CAMERA_MAX_SPEED * dt
        if step.length() > max_step:
            step.scale_to_length(max_step)
        self._camera_pos += step
        self.camera.center_on(self._camera_pos)
