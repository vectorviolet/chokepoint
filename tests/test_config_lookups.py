"""TowerConfig's 1-based lookups, the shared shot helpers and the enemy factory."""

from pygame.math import Vector2

from domain.game_state import (
    GROUND_TOWER_TYPES,
    MUZZLE_FLASH_TYPES,
    PLANE_TYPE,
    TowerConfig,
)
from gameplay.combat.enemy import Enemy
from gameplay.combat.enemy_factory import TANK_TYPES, create_enemy
from gameplay.combat.shots import discard_shot, is_out_of_bounds
from gameplay.combat.tank import Tank
from gameplay.towers import GROUND_TOWER_TYPES as EXPORTED_GROUND
from gameplay.towers import PLANE_TYPE as EXPORTED_PLANE
from gameplay.towers.ground_tower import GroundTower
from gameplay.towers.factory import TowerFactory

from conftest import FakeContext


def small_config(min_ranges=None) -> TowerConfig:
    return TowerConfig(
        prices=[[10], [20, 30], [40, 50, 60], [70, 80]],
        max_levels=[1, 2, 3, 2],
        ranges=[[1], [2, 3], [4, 5, 6], [7, 8]],
        damages=[[11], [12, 13], [14, 15, 16], [17, 18]],
        speeds=[[21], [22, 23], [24, 25, 26], [27, 28]],
        hps=[[31], [32, 33], [34, 35, 36], None],
        shoot_sounds=["a", "b", "c", None],
        min_ranges=min_ranges or [],
    )


def test_lookups_take_one_based_type_and_level():
    c = small_config()
    assert c.buy_price(3) == 40
    assert c.price_at(2, 2) == 30
    assert c.spent_at(3, 2) == 90
    assert c.max_level(4) == 2
    assert c.range_at(3, 3) == 6
    assert c.damage_at(2, 1) == 12
    assert c.speed_at(4, 2) == 28
    assert c.hp_at(2, 2) == 33
    assert c.hp_at(PLANE_TYPE, 1) is None
    assert c.shoot_sound(1) == "a"
    assert c.shoot_sound(PLANE_TYPE) is None
    assert c.plane_upgrade_price == 80


def test_min_range_is_zero_when_the_config_has_none():
    assert small_config().min_range_at(3, 2) == 0
    c = small_config(min_ranges=[[0], [0, 0], [5, 6, 7]])
    assert c.min_range_at(3, 2) == 6
    assert c.min_range_at(PLANE_TYPE, 1) == 0  # fewer rows than types


def test_tower_types_are_one_list_for_domain_and_gameplay():
    assert EXPORTED_GROUND is GROUND_TOWER_TYPES
    assert EXPORTED_PLANE == PLANE_TYPE
    assert set(MUZZLE_FLASH_TYPES) <= set(GROUND_TOWER_TYPES)


def test_twin_barrels_rule(assets, tower_config):
    def twin(tower_type, level):
        tower = TowerFactory.create(
            tower_type, 1, 1, tower_config, assets, object(), 3000, level
        )
        assert isinstance(tower, GroundTower)
        return tower.has_twin_barrels

    assert twin(1, 1)
    assert not twin(2, 1)
    assert not twin(3, 1)
    assert twin(3, 2)


def test_discard_shot_removes_once_and_ignores_a_missing_shot():
    shot, other = object(), object()
    bullets = [other, shot]
    discard_shot(bullets, shot)
    discard_shot(bullets, shot)
    assert bullets == [other]


def test_is_out_of_bounds_is_inclusive_of_the_map_edges():
    ctx = FakeContext(map_width=100, map_height=50)
    assert not is_out_of_bounds(Vector2(0, 0), ctx)
    assert not is_out_of_bounds(Vector2(100, 50), ctx)
    assert is_out_of_bounds(Vector2(-0.1, 10), ctx)
    assert is_out_of_bounds(Vector2(100.1, 10), ctx)
    assert is_out_of_bounds(Vector2(10, -1), ctx)
    assert is_out_of_bounds(Vector2(10, 50.1), ctx)


def test_the_enemy_factory_picks_tanks_by_type(assets):
    path = [Vector2(0, 0), Vector2(100, 0)]
    for enemy_type in (1, 2, 3, 4, *TANK_TYPES):
        enemy = create_enemy(7, enemy_type, 1, path, assets)
        assert enemy.id == 7
        assert enemy.enemy_type == enemy_type
        assert type(enemy) is (Tank if enemy_type in TANK_TYPES else Enemy)
