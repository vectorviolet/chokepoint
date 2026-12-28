"""The shots in flight in a save file (its `shots` list; ADR 0013).

Each shot writes and reads its own state (`to_save()` / `restore()` of
Projectile, Bomb and TankBullet). This module adds and resolves who fired it,
which only the battle knows, and keeps the order the shots update in:

- a tower's missile or bomb: "tower", the firing tower's place in the saved
  `towers` list; None once that tower is gone (an orphan shot), then "after",
  the place of the tower it updates right after (None: before every tower);
- a tank's shell: "tank", the firing tank's enemy id; None once it is gone.

A shot that can't be restored (a reference that no longer resolves, a damaged
or hand-edited entry) is skipped with a warning: it never costs the run.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from domain.game_state import MISSILE_TYPE, PLANE_TYPE
from gameplay.battle import in_flight
from gameplay.combat.enemy_factory import TANK_TYPES, create_enemy
from gameplay.combat.projectile import Bomb, LostTarget, Projectile
from gameplay.combat.shots import saved_point
from gameplay.combat.tank import Tank, TankBullet
from gameplay.towers import PlaneTower, TowerFactory

if TYPE_CHECKING:
    from app.game import Game
    from gameplay.combat.enemy import Enemy

logger = logging.getLogger(__name__)


# ── save ─────────────────────────────────────────────────────────────────────


def shots_to_save(game: Game) -> list[dict]:
    """The `shots` list: towers' shots, then tanks' shells, each in the order
    they update in."""
    return _tower_shots(game) + _tank_shells(game)


def _tower_shots(game: Game) -> list[dict]:
    entries = [
        {**shot.to_save(game), "tower": place}
        for place, tower in enumerate(game.towers)
        for shot in in_flight(tower)
    ]
    places = {id(tower): place for place, tower in enumerate(game.towers)}
    for orphan in game.orphan_tower_shots:
        after = None if orphan.after is None else places.get(id(orphan.after))
        entries.append({**orphan.shot.to_save(game), "tower": None, "after": after})
    return entries


def _tank_shells(game: Game) -> list[dict]:
    """A void shell (its target sold or wrecked) is left out: it would only be
    removed on its next update."""
    shells: list = [
        (enemy.id, shell) for enemy in game.enemies for shell in in_flight(enemy)
    ]
    shells += [(None, orphan.shot) for orphan in game.orphan_tank_shells]
    return [
        {**shell.to_save(game), "tank": tank}
        for tank, shell in shells
        if not shell.is_void(game.towers)
    ]


# ── load ─────────────────────────────────────────────────────────────────────


def restore_shots(game: Game, saved: object, towers: list) -> None:
    """Puts the saved shots back into the loaded run. `towers` has the tower
    of each saved `towers` entry, None for one that was dropped. `saved` is
    the file's `shots` value (None: a save without one)."""
    if saved is None:
        return
    if not isinstance(saved, list):
        logger.warning("Skipped the saved shots in flight: not a list")
        return
    restorers = {
        Projectile.save_kind: _restore_missile,
        Bomb.save_kind: _restore_bomb,
        TankBullet.save_kind: _restore_shell,
    }
    for entry in saved:
        try:
            restorers[entry["kind"]](game, entry, towers)
        except Exception:  # whatever is wrong with it, the run still loads
            logger.warning("Skipped a saved shot: %r", entry, exc_info=True)


def _tower_at(towers: list, place: object):
    """The restored tower of saved entry `place`, or ValueError."""
    if type(place) is not int or not 0 <= place < len(towers):
        raise ValueError(f"no tower at {place!r}")
    tower = towers[place]
    if tower is None:
        raise ValueError(f"the tower at {place} was removed")
    return tower


def _tower_before(towers: list, place: object):
    """The tower an orphan updates after: the saved one, or if that was
    removed on loading, the nearest one before it (None: before every
    tower)."""
    if place is None:
        return None
    if type(place) is not int or not 0 <= place < len(towers):
        raise ValueError(f"no tower at {place!r}")
    return next((t for t in reversed(towers[: place + 1]) if t is not None), None)


def _shooter(game: Game, entry: dict, towers: list, tower_type: int, level: int):
    """(the tower that fired `entry`, whether it is gone). A gone one is
    stood in for by a new tower that is on no list: it takes the credit
    nothing shows any more, as the departed tower did."""
    if entry["tower"] is not None:
        tower = _tower_at(towers, entry["tower"])
        if tower.tower_type != tower_type:
            raise ValueError(f"a type {tower.tower_type} tower can't have fired it")
        return tower, False
    stand_in = TowerFactory.create(
        tower_type,
        0,
        0,
        game.tower_config,
        game.assets,
        game.audio,
        game.tilemap.map_width,
        level=level,
        map_height=game.tilemap.map_height,
    )
    if isinstance(stand_in, PlaneTower):
        stand_in.record = game.game_state.air_strike
    return stand_in, True


def _enemy_with_id(game: Game, enemy_id: object) -> Enemy:
    enemy = next((e for e in game.enemies if e.id == enemy_id), None)
    if enemy is None:
        raise ValueError(f"no enemy {enemy_id!r}")
    return enemy


def _add_tower_shot(game: Game, entry: dict, towers: list, shot, gone: bool) -> None:
    if gone:
        after = _tower_before(towers, entry["after"])
        game.restore_orphan_shot(shot.tower, shot, after)
    else:
        shot.tower.bullets.append(shot)


def _restore_missile(game: Game, entry: dict, towers: list) -> None:
    level = entry["level"]
    max_level = game.tower_config.max_level(MISSILE_TYPE)
    if type(level) is not int or not 1 <= level <= max_level:
        raise ValueError(f"no level {level!r}")
    tower, gone = _shooter(game, entry, towers, MISSILE_TYPE, level)
    target: Enemy | LostTarget
    if entry["target"] is None:
        target = LostTarget(saved_point(entry["target_position"]))
    else:
        target = _enemy_with_id(game, entry["target"])
    missile = Projectile(target, tower, level=level)
    missile.restore(entry, game)
    _add_tower_shot(game, entry, towers, missile, gone)


def _restore_bomb(game: Game, entry: dict, towers: list) -> None:
    plane, gone = _shooter(game, entry, towers, PLANE_TYPE, 1)
    bomb = Bomb(plane, saved_point(entry["velocity"]))
    bomb.restore(entry, game)
    _add_tower_shot(game, entry, towers, bomb, gone)


def _restore_shell(game: Game, entry: dict, towers: list) -> None:
    target = _tower_at(towers, entry["target"])
    if target.is_flying or target.is_destroyed():
        raise ValueError("a shell can't be flying at a plane or a wreck")
    tank: Enemy
    if entry["tank"] is None:
        # A stand-in for the departed tank: on no list, it only holds the shell.
        tank = create_enemy(
            0,
            min(TANK_TYPES),
            game.game_state.level,
            game.tilemap.waypoints,
            game.assets,
        )
    else:
        tank = _enemy_with_id(game, entry["tank"])
    if not isinstance(tank, Tank):
        raise ValueError(f"no tank {entry['tank']!r}")
    shell = TankBullet(tank, target)
    shell.restore(entry, game)
    if entry["tank"] is None:
        game.restore_orphan_shell(tank, shell)
    else:
        tank.bullets.append(shell)
