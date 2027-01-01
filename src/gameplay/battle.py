"""The battle itself -- towers, enemies, waves and their bullets -- stepped in
fixed ticks and drawn through a camera.

Shared by the real game (`app.game.Game`) and the main menu's live
background (`gameplay.menu_demo.MenuDemo`), so both run the exact same
simulation. A subclass provides the state it operates on:

    towers, enemies   lists of towers / enemies
    game_state        a GameState (game clock, speed, money, lives, level)
    wave_manager      a WaveManager, or None
    tilemap           the Tilemap (map size, terrain to draw)
    bomb_impacts      a ui.bomb_impact_feedback.BombImpactFeedback, or None:
                      the explosions where bombs land (drawn over towers,
                      under enemies); the owner updates and clears it
    hit_feedback      a ui.hit_feedback.HitFeedback, or None: the white
                      flash on a hit enemy or tower (drawn right over it)
                      and the hit's spark (with the explosions); the owner
                      updates and clears it
    death_feedback    a ui.death_feedback.DeathFeedback, or None: a killed
                      enemy's or destroyed tower's explosion (with the
                      bomb explosions); the owner updates and clears it
    shot_smoke        a ui.shot_smoke.ShotSmoke, or None: the smoke of firing
                      cannons and flying missiles, on game time (drawn over the
                      ground towers, under their shots); the owner clears it

and may override the two hooks below for its own rules. It also satisfies
domain.protocols.IGameContext, which projectiles and tanks are updated with.

It keeps its own orphan shots (`orphan_shots`): shots still in flight
whose shooter is gone -- a plane that left the map, a tower or wreck
sold, a tank killed or escaped. They are adopted where the shooter is
removed, keep flying and hit like any other, credited to their shooter; an
owner that resets the battle (new game, load, a new demo run) calls
`_clear_orphan_shots()`. A tower sold outside the tick is reported with
`_tower_sold()` (the game's placement controller does).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pygame

from domain.game_state import MISSILE_TYPE
from domain.protocols import is_armed
from gameplay.combat.enemy_plane import EnemyPlane
from gameplay.combat.targeting import EnemyGrid, TowerGrid
from ui import hp_bar
from ui.arrows import map_rect
from ui.tower_painter import TowerPainter

if TYPE_CHECKING:
    from domain.game_state import GameState
    from gameplay.combat.enemy import Enemy
    from gameplay.combat.wave_manager import WaveManager
    from gameplay.tilemap import Tilemap
    from gameplay.towers import BaseTower
    from ui.bomb_impact_feedback import BombImpactFeedback
    from ui.death_feedback import DeathFeedback
    from ui.hit_feedback import HitFeedback
    from ui.range_area import RangeArea
    from ui.shot_smoke import ShotSmoke


class OrphanShot:
    """A shot in flight whose shooter (`source`) is gone. The shot stays in
    its source's `bullets`, which it leaves when it lands, and keeps the
    source as the one credited with its kills and money.

    `after`, for a tower's shot: the live tower it updates right after,
    keeping its source's place in the update order (None: before every
    tower). Tank shells don't use it."""

    __slots__ = ("source", "shot", "after")

    def __init__(self, source, shot, after=None) -> None:
        self.source = source
        self.shot = shot
        self.after = after

    def update(self, ctx) -> bool:
        """Moves the shot on; True once it has landed."""
        self.shot.update(ctx)
        return not any(b is self.shot for b in self.source.bullets)


def in_flight(source) -> list:
    """`source`'s shots that outlive it: those still in flight. Instant
    hits and cosmetic flashes (no `outlives_source`) go with their source."""
    return [
        b
        for b in getattr(source, "bullets", ())
        if getattr(b, "outlives_source", False)
    ]


def _update_orphans(orphans, ctx, landed: set) -> None:
    for orphan in orphans:
        if orphan.update(ctx):
            landed.add(id(orphan))


def world_in_view(surface: pygame.Surface, camera) -> pygame.Rect:
    """What `surface` shows of the world, and a little more for rounding."""
    clip = surface.get_clip()
    return pygame.Rect(
        camera.screen_to_world(clip.topleft),
        (clip.width / camera.scale, clip.height / camera.scale),
    ).inflate(4, 4)


class BattleSimulation:
    # Provided by the subclass (see the module docstring); declared here for
    # the type checker only.
    towers: list[BaseTower]
    enemies: list[Enemy]
    game_state: GameState
    wave_manager: WaveManager | None
    tilemap: Tilemap
    bomb_impacts: BombImpactFeedback | None = None
    hit_feedback: HitFeedback | None = None
    death_feedback: DeathFeedback | None = None
    shot_smoke: ShotSmoke | None = None
    # The merged range area drawn while placing (the game has one, the menu
    # demo never shows it).
    range_area: RangeArea | None = None
    # This tick's grid of the towers while enemies update, for tanks
    # (IGameContext is free to lack it); None the rest of the time.
    tower_grid: TowerGrid | None = None
    # Kept from tick to tick and frame to frame, each made on first use: the
    # grid behind `tower_grid`, the towers the tiles in `_blocked` were read
    # from, and what draws the ground towers.
    _kept_tower_grid: TowerGrid | None = None
    _blocked_by: list | None = None
    _blocked: frozenset[tuple] = frozenset()
    _tower_painter: TowerPainter | None = None
    # OrphanShots whose shooter was removed: towers' shots in update order
    # (see _tower_removed), and tanks' shells. Always replaced, never
    # mutated in place, so the empty class defaults are safe to share.
    _orphan_tower_shots: tuple | list = ()
    _orphan_tank_shells: tuple | list = ()
    # While waves_only() is active: the enemies that reached the end.
    _escaped_unopposed: list | None = None

    def set_reduce_flashing(self, on: bool) -> None:
        """The "Reduce flashing" accessibility setting: tells the feedback
        classes (no white hit flash, dimmer explosion fireballs). Applies on
        the next draw."""
        for feedback in (self.bomb_impacts, self.hit_feedback, self.death_feedback):
            if feedback is not None:
                feedback.reduce_flashing = on

    # ── IGameContext interface ────────────────────────────────────────────────

    @property
    def speed(self) -> int:
        return self.game_state.speed

    @property
    def time_ms(self) -> float:
        return self.game_state.time_ms

    @property
    def map_width(self) -> int:
        return self.tilemap.map_width

    @property
    def map_height(self) -> int:
        return self.tilemap.map_height

    def increase_money(self, amount: int) -> None:
        self.game_state.increase_money(amount)

    def enemy_killed(self, enemy) -> None:
        self._tank_removed(enemy)
        self._on_enemy_killed(enemy)  # before the reward: the HUD holds it back
        self.increase_money(enemy.kill_money)
        if self.death_feedback is not None:  # cosmetic: its explosion
            self.death_feedback.enemy_died(enemy.position, enemy.big_death_blast)

    def bomb_landed(self, position, radius: float) -> None:
        """A bomb landed (its damage is already dealt): show its explosion."""
        if self.bomb_impacts is not None:
            self.bomb_impacts.bomb_landed(position, radius)

    def tower_destroyed(self, tower) -> None:
        """A tower's HP just ran out, making it a wreck: show its explosion.
        Cosmetic only."""
        if self.death_feedback is not None:
            self.death_feedback.tower_destroyed(tower.position)

    def cannon_fired(self, tower) -> None:
        """A cannon fired: smoke at its barrel's tip. Cosmetic only."""
        if self.shot_smoke is not None:
            self.shot_smoke.cannon_fired(
                tower.barrel_tip(), tower.barrel_direction(), self.time_ms
            )

    def missile_moved(self, missile) -> None:
        """A missile flew on: its smoke trail. Cosmetic only."""
        if self.shot_smoke is not None:
            self.shot_smoke.missile_moved(missile, self.time_ms)

    def target_hit(self, target, hit_from) -> None:
        """An enemy or tower took a hit (its damage is dealt or about to be):
        show it. Cosmetic only."""
        if self.hit_feedback is not None:
            self.hit_feedback.target_hit(target, hit_from)

    # ── hooks ─────────────────────────────────────────────────────────────────

    def _on_tower_positions(self, positions: set[tuple]) -> None:
        """The build tiles towers occupy, refreshed every tick."""

    def _on_enemy_killed(self, enemy) -> None:
        """An enemy was killed (it's already removed); its reward is paid right
        after this hook."""

    def _on_enemy_escaped(self, enemy) -> None:
        """An enemy reached the end of the path (it's already removed)."""
        self.game_state.decrease_lives(enemy.damage)

    # ── simulation ────────────────────────────────────────────────────────────

    @contextmanager
    def waves_only(self) -> Iterator[list]:
        """Ticks inside run the waves alone, for set-up tools that
        fast-forward one (the play-test save script): towers stand idle and
        nothing fights, and enemies that reach the end of the path skip
        _on_enemy_escaped() (no lives lost, no game over). They are
        collected in the yielded list instead."""
        escaped: list = []
        self._escaped_unopposed = escaped
        try:
            yield escaped
        finally:
            self._escaped_unopposed = None

    def _tick(self) -> None:
        """One fixed simulation step: game time first, then everything
        that reads it."""
        self.game_state.tick()
        self._update_towers()
        self._update_enemies()

    def _update_towers(self) -> None:
        if self._escaped_unopposed is not None:
            return  # waves_only(): the towers stand idle
        self._remove_gone_towers()
        started = self.game_state.is_started
        # Orphan shots update where their tower was in the order, so the
        # same shot as before lands first and takes the kill.
        groups: dict = {}
        if started:
            for orphan in self._orphan_tower_shots:
                key = None if orphan.after is None else id(orphan.after)
                groups.setdefault(key, []).append(orphan)
        landed: set = set()
        if groups:
            _update_orphans(groups.pop(None, ()), self, landed)
        positions = self._update_tower_loop(started, groups, landed)
        for rest in groups.values():  # their tower left unannounced
            _update_orphans(rest, self, landed)
        if landed:
            self._orphan_tower_shots = [
                o for o in self._orphan_tower_shots if id(o) not in landed
            ]
        self._on_tower_positions(positions)

    def _remove_gone_towers(self) -> None:
        """Drops the towers that should go (a plane that left the map) from
        `towers`, reporting each one. A wreck stays."""
        if not any([tower.should_remove() for tower in self.towers]):
            return
        kept: list[BaseTower] = []
        for tower in self.towers:
            if tower.should_remove():
                self._tower_removed(tower, kept[-1] if kept else None)
                if self.game_state.selected_tower is tower:
                    # A plane that left the map: its info panel closes.
                    self.game_state.selected_tower = None
            else:
                kept.append(tower)
        self.towers[:] = kept

    def _update_tower_loop(
        self, started: bool, groups: dict, landed: set
    ) -> set[tuple]:
        """Updates every tower and, while `started`, its bullets, with each
        tower's orphan `groups` right after it. Returns the positions the
        towers block."""
        # Enemies don't move while towers update, and kills only remove
        # them, which the grid notices: one grid serves the whole loop.
        enemy_grid = EnemyGrid(self.enemies)
        for tower in self.towers:
            tower.update(self.game_state, self.enemies, enemy_grid)
            if started and tower.bullets:
                for bullet in list(tower.bullets):  # copy: a landing bomb leaves
                    bullet.update(self)
            if groups:
                _update_orphans(groups.pop(id(tower), ()), self, landed)
        return self._blocked_positions()

    def _blocked_positions(self) -> set[tuple]:
        """The build tiles the towers occupy, as a set of the caller's own. A
        tower never changes its tile, so they are read again only when the
        list holds other towers."""
        if self._blocked_by != self.towers:
            self._blocked_by = list(self.towers)
            positions = (tower.get_blocking_position() for tower in self.towers)
            self._blocked = frozenset(pos for pos in positions if pos)
        return set(self._blocked)

    # ── orphan shots ──────────────────────────────────────────────────────────

    @property
    def orphan_shots(self) -> list:
        """Every OrphanShot in flight: towers' shots, then tanks' shells."""
        return [*self._orphan_tower_shots, *self._orphan_tank_shells]

    @property
    def orphan_tower_shots(self) -> list:
        """Towers' orphan shots, in update order."""
        return list(self._orphan_tower_shots)

    @property
    def orphan_tank_shells(self) -> list:
        """Tanks' orphan shells, in update order."""
        return list(self._orphan_tank_shells)

    def restore_orphan_shot(self, source, shot, after=None) -> None:
        """Puts back a saved orphan of a tower (`after` as in OrphanShot),
        behind those already there: restore them in their saved order."""
        source.bullets.append(shot)
        orphan = OrphanShot(source, shot, after)
        self._orphan_tower_shots = [*self._orphan_tower_shots, orphan]

    def restore_orphan_shell(self, source, shell) -> None:
        """restore_orphan_shot() for a tank's shell."""
        source.bullets.append(shell)
        self._orphan_tank_shells = [
            *self._orphan_tank_shells,
            OrphanShot(source, shell),
        ]

    def shots(self) -> Iterator:
        """Every shot object the battle draws: towers' (a plane's bombs
        included), armed enemies', and the orphans'. Muzzle flashes are among
        them; the ones that fly on have `outlives_source`."""
        for tower in self.towers:
            yield from tower.bullets
        for enemy in self.enemies:
            if is_armed(enemy):
                yield from enemy.bullets
        for orphan in self.orphan_shots:
            yield orphan.shot

    def _tower_sold(self, tower, index: int) -> None:
        """`tower`, at `index` in `towers`, was sold and removed between
        ticks: its shots in flight carry on."""
        self._tower_removed(tower, self.towers[index - 1] if index > 0 else None)

    def _tower_removed(self, tower, after) -> None:
        """`tower` leaves the battle; `after` is the live tower that came
        before it in `towers` (None: it was first). Its shots in flight
        carry on in its place in the update order: right after `after`'s
        shots and orphans, ahead of the orphans that updated after it."""
        shots = in_flight(tower)
        orphans = self._orphan_tower_shots
        followers = [o for o in orphans if o.after is tower]
        if not shots and not followers:
            return
        rank = {id(t): i for i, t in enumerate(self.towers)}
        after_rank = -1 if after is None else rank.get(id(after), len(rank))

        def later(o) -> bool:
            if o.after is tower:
                return True
            return o.after is not None and rank.get(id(o.after), len(rank)) > after_rank

        at = next((i for i, o in enumerate(orphans) if later(o)), len(orphans))
        for o in followers:
            o.after = after
        new = [OrphanShot(tower, shot, after) for shot in shots]
        self._orphan_tower_shots = [*orphans[:at], *new, *orphans[at:]]

    def _tank_removed(self, enemy) -> list:
        """`enemy` died or escaped: a tank's shells in flight carry on.
        Returns their new OrphanShots."""
        new = [OrphanShot(enemy, shell) for shell in in_flight(enemy)]
        if new:
            self._orphan_tank_shells = [*self._orphan_tank_shells, *new]
        return new

    def _update_tank_shells(self, orphans) -> None:
        """Moves `orphans` (tanks' shells) one tick and forgets the landed."""
        landed: set = set()
        _update_orphans(orphans, self, landed)
        if landed:
            self._orphan_tank_shells = [
                o for o in self._orphan_tank_shells if id(o) not in landed
            ]

    def _clear_orphan_shots(self) -> None:
        """The battle is reset (new game, load, a new demo run): the orphan
        shots go with it. A load then puts the saved ones back."""
        self._orphan_tower_shots = ()
        self._orphan_tank_shells = ()

    def _update_enemies(self) -> None:
        # Shells of tanks killed this tick fly on first, before the wave
        # can be cleared and auto-pause the run: every shell moves on the
        # tick its tank died, as its live shells would.
        if self._orphan_tank_shells and self.game_state.is_started:
            self._update_tank_shells(self._orphan_tank_shells)
        if self.wave_manager:
            self.wave_manager.update(self.enemies, self.game_state)
        # Towers don't move or get removed while enemies update.
        grid = self._kept_tower_grid
        if grid is None or grid.towers is not self.towers:
            grid = self._kept_tower_grid = TowerGrid(self.towers)
        grid.refresh()
        self.tower_grid = grid
        try:
            for enemy in list(self.enemies):  # copy: reaching the end removes it
                self._step_enemy(enemy)
        finally:
            self.tower_grid = None
        if self.game_state.selected_enemy not in self.enemies:
            self.game_state.selected_enemy = None  # it died or escaped

    def _step_enemy(self, enemy) -> None:
        """One tick for `enemy`: it escapes at the end of the path, else it
        moves and, if armed, fights."""
        if enemy.reached_end():
            self._enemy_escaped(enemy)
            return
        if not self.game_state.is_started:
            return
        enemy.move(self.game_state.speed)
        if self._escaped_unopposed is not None:
            return  # waves_only(): no fighting
        if is_armed(enemy):
            enemy.update_combat(self)
            for bullet in list(enemy.bullets):
                bullet.update(self)

    def _enemy_escaped(self, enemy) -> None:
        """`enemy` reached the end of the path: it leaves, its shells fly on
        and the escape is reported."""
        self.enemies.remove(enemy)
        escaped_shells = self._tank_removed(enemy)
        if escaped_shells and self.game_state.is_started:
            # Adopted after the orphan pass above: they move now, on the
            # tick their tank escaped, as it skips its own bullet update.
            self._update_tank_shells(escaped_shells)
        if self._escaped_unopposed is not None:
            self._escaped_unopposed.append(enemy)
        else:
            self._on_enemy_escaped(enemy)

    # ── rendering ─────────────────────────────────────────────────────────────

    # A hook: the game overrides it.
    def _show_placement_ranges(self) -> bool:  # noqa: PLR6301
        """True while the ground towers' merged range area is shown (the game,
        while a tower is being placed and the setting is on); the menu demo
        never."""
        return False

    # A hook: the game overrides it.
    def _draw_ground_marks(self, surface: pygame.Surface, camera) -> None:  # noqa: PLR6301
        """What lies on the ground, under every tower (the game's arrows along
        the enemies' path before the first round; the menu demo has none)."""

    # A hook: the game overrides it.
    def _draw_air_marks(self, surface: pygame.Surface, camera) -> None:  # noqa: PLR6301
        """What is shown over the towers and the walking enemies, under the planes
        (the game's arrows along the enemy planes' line before the first come)."""

    def _draw_battle(self, surface: pygame.Surface, camera) -> None:
        """Terrain, then the merged range
        area of the ground towers if _show_placement_ranges(), then the ground
        marks, then the ground towers (every platform, then every turret),
        the smoke of their shots and the shots, then enemies and theirs (a hit
        one's flash right over it), then bomb and death explosions and hit sparks, then the air marks and
        the planes over all of them (they fly), the enemy's first and then the air
        strike's, then every HP bar on top so neither fire nor a plane hides one."""
        self.tilemap.draw(surface, camera)
        self._draw_range_area(surface, camera)
        self._draw_ground_marks(surface, camera)
        self._draw_ground_towers(surface, camera)

        # Shots whose tower is gone: drawn where its shots would be. A
        # departed plane's bombs keep their layer, with the planes below.
        ground_orphans = []
        flying_orphans = []
        for orphan in self._orphan_tower_shots:
            if getattr(orphan.source, "is_flying", False):
                flying_orphans.append(orphan)
            else:
                ground_orphans.append(orphan)
        self._draw_orphans(surface, camera, ground_orphans)

        self._draw_enemies(surface, camera)
        self._draw_orphans(surface, camera, self._orphan_tank_shells)
        self._draw_explosions(surface, camera)
        self._draw_air_marks(surface, camera)
        self._draw_enemy_planes(surface, camera)

        # Planes fly: bombs of planes that left the map first, then each
        # plane with its shadow, its falling bombs under it and, if
        # selected, its splash ring.
        self._draw_orphans(surface, camera, flying_orphans)
        self._draw_planes(surface, camera)
        self._draw_hp_bars(surface, camera)

    def _draw_range_area(self, surface: pygame.Surface, camera) -> None:
        if self._show_placement_ranges():
            # Before any tower, so no tower is covered by the area.
            assert self.range_area is not None
            self.range_area.draw(
                surface,
                camera,
                [t for t in self.towers if not t.is_flying and not t.is_destroyed()],
            )

    def _draw_ground_towers(self, surface: pygame.Surface, camera) -> None:
        """The towers, then the missiles still leaving from under their launchers,
        then the smoke, then the other shots: a turret, a muzzle flash and a
        missile reach over the next tower. The planes come after the explosions."""
        if self._tower_painter is None:
            self._tower_painter = TowerPainter()
        self._tower_painter.draw(
            surface,
            camera,
            self.towers,
            selected=self.game_state.selected_tower,
            hit_feedback=self.hit_feedback,
        )
        # A map full of cannons has flashes everywhere: only those in view.
        view = world_in_view(surface, camera)
        shots = []
        for tower in self.towers:
            if tower.bullets and not tower.is_flying:
                seen = [b for b in tower.bullets if view.colliderect(b.rect)]
                if tower.tower_type == MISSILE_TYPE and seen:
                    leaving = [b for b in seen if tower.is_covering(b)]
                    if leaving:
                        self._draw_leaving(surface, camera, tower, leaving)
                        seen = [b for b in seen if b not in leaving]
                shots += seen
        if self.shot_smoke is not None:
            self.shot_smoke.draw(surface, camera, self.time_ms)
        for shot in shots:
            camera.draw(surface, shot)

    def _draw_leaving(self, surface: pygame.Surface, camera, tower, missiles) -> None:
        """Missiles that slide out from under their launcher: over the neighbors,
        as in flight, with the launcher drawn again on top."""
        for missile in missiles:
            camera.draw(surface, missile)
        camera.draw(surface, tower)
        if self.hit_feedback is not None:
            self.hit_feedback.draw_flash(surface, camera, tower, turret_only=True)

    def _draw_enemies(self, surface: pygame.Surface, camera) -> None:
        for enemy in self.enemies:
            if enemy.is_flying:
                continue  # drawn over the explosions
            camera.draw(surface, enemy)
            armed = enemy if is_armed(enemy) else None
            if armed is not None:
                armed.draw_muzzle(surface, camera)
            if self.hit_feedback is not None:
                self.hit_feedback.draw_flash(surface, camera, enemy)
            if armed is not None:
                for bullet in armed.bullets:
                    camera.draw(surface, bullet)

    def _draw_enemy_planes(self, surface: pygame.Surface, camera) -> None:
        """Their shadows, then the planes with the flash and sparks of their hits.
        Only over the map: zoomed out, its surroundings show, where planes wait for
        the edge or have crossed it."""
        planes = [enemy for enemy in self.enemies if isinstance(enemy, EnemyPlane)]
        if not planes:
            return
        old_clip = surface.get_clip()
        map_size = (self.tilemap.map_width, self.tilemap.map_height)
        surface.set_clip(old_clip.clip(map_rect(camera, map_size)))
        for plane in planes:
            plane.draw_shadow(surface, camera)
        for plane in planes:
            camera.draw(surface, plane)
            if self.hit_feedback is not None:
                self.hit_feedback.draw_flash(surface, camera, plane)
        if self.hit_feedback is not None:
            self.hit_feedback.draw_air_sparks(surface, camera)
        surface.set_clip(old_clip)

    def _draw_explosions(self, surface: pygame.Surface, camera) -> None:
        if self.bomb_impacts is not None:
            self.bomb_impacts.draw(surface, camera)
        if self.death_feedback is not None:
            self.death_feedback.draw_blasts(surface, camera)
        if self.hit_feedback is not None:
            self.hit_feedback.draw_sparks(surface, camera)

    def _draw_planes(self, surface: pygame.Surface, camera) -> None:
        for tower in self.towers:
            if tower.is_flying:
                tower.draw(self.game_state, camera, surface)  # with its bombs

    def _is_over_map(self, enemy) -> bool:
        x, y = enemy.position
        return 0 <= x <= self.tilemap.map_width and 0 <= y <= self.tilemap.map_height

    def _draw_hp_bars(self, surface: pygame.Surface, camera) -> None:
        selected = self.game_state.selected_tower
        for tower in self.towers:
            hp = tower.hp
            if hp is None or tower.is_destroyed():
                continue  # a wreck has no HP bar, selected or not
            max_hp = tower.max_hp
            if hp == max_hp and tower is not selected:
                continue  # most towers: hp_bar.draw() shows nothing at full HP
            hp_bar.draw(
                surface,
                camera,
                tower.position,
                hp,
                max_hp,
                force=tower is selected,
            )
        for enemy in self.enemies:
            if enemy.is_flying and not self._is_over_map(enemy):
                continue
            hp_bar.draw(
                surface,
                camera,
                enemy.position,
                enemy.hp,
                enemy.max_hp,
                force=enemy is self.game_state.selected_enemy,
            )

    @staticmethod
    def _draw_orphans(surface, camera, orphans) -> None:
        for orphan in orphans:
            camera.draw(surface, orphan.shot)
