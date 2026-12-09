"""The order inside BattleSimulation's enemy tick (issue #38): `is_started`
is read live, so an escape that ends the run stops the enemies after it, and
the tick's tower grid never outlives the tick."""

import pytest
from pygame.math import Vector2

from domain.game_state import GameState
from gameplay.battle import BattleSimulation
from gameplay.combat.enemy import Enemy


class FakeTilemap:
    map_width = 3008
    map_height = 2176


class Battle(BattleSimulation):
    def __init__(self, enemies):
        self.towers = []
        self.enemies = enemies
        self.wave_manager = None
        self.tilemap = FakeTilemap()
        self.game_state = GameState(start_money=0, start_lives=10)
        self.game_state.is_started = True

    def _on_enemy_escaped(self, enemy) -> None:
        self.game_state.is_started = False  # the run ends on this escape


def make_enemy(assets, enemy_id):
    waypoints = [Vector2(600, 500), Vector2(1600, 500)]
    return Enemy(enemy_id, 1, 1, waypoints, assets)


def test_an_escape_that_ends_the_run_stops_the_enemies_after_it(assets):
    escaping = make_enemy(assets, 1)
    escaping.waypoint_index = len(escaping.waypoints)  # at the end of the path
    after = make_enemy(assets, 2)
    start = Vector2(after.position)
    battle = Battle([escaping, after])

    battle._update_enemies()

    assert battle.enemies == [after]
    assert after.position == start  # is_started was read again: it didn't move


def test_the_tower_grid_is_dropped_when_an_enemy_step_fails(assets):
    enemy = make_enemy(assets, 1)
    battle = Battle([enemy])

    def fail() -> bool:
        assert battle.tower_grid is not None  # built for the tick
        raise RuntimeError("boom")

    enemy.reached_end = fail  # type: ignore[method-assign]

    with pytest.raises(RuntimeError):
        battle._update_enemies()

    assert battle.tower_grid is None
