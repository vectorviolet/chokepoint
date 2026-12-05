"""domain.protocols.is_armed: the fast stand-in for isinstance(enemy, ArmedEnemy)."""

import pytest

from domain.protocols import ArmedEnemy, is_armed
from gameplay.combat.enemy import Enemy
from gameplay.combat.tank import Tank


class _Armed:
    def __init__(self):
        self.bullets = []

    def update_combat(self, ctx): ...

    def draw_muzzle(self, surface, camera): ...


class _NoBullets:
    def update_combat(self, ctx): ...

    def draw_muzzle(self, surface, camera): ...


class _NoMuzzle:
    bullets: list = []

    def update_combat(self, ctx): ...


@pytest.mark.parametrize("cls", [_Armed, _NoBullets, _NoMuzzle, object])
def test_agrees_with_the_protocol_check_for_plain_classes(cls):
    obj = cls()
    assert is_armed(obj) == isinstance(obj, ArmedEnemy)


def test_a_tank_is_armed_and_a_soldier_is_not(assets):
    waypoints = [(0, 0), (100, 0)]
    from pygame.math import Vector2

    path = [Vector2(p) for p in waypoints]
    soldier = Enemy(1, 1, 1, path, assets)
    tank = Tank(2, 5, 1, path, assets)
    assert not is_armed(soldier)
    assert is_armed(tank)
    assert is_armed(tank) == isinstance(tank, ArmedEnemy)
    assert is_armed(soldier) == isinstance(soldier, ArmedEnemy)
