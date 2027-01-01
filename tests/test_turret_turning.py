"""Smooth turret turning (issue #83): the drawn barrel eases toward its
target at its `turn_rate`, in game time, and a loaded tower fires once it
points there (#305)."""

import math

import pytest
from pygame.math import Vector2

from domain.game_state import GameState
from gameplay import rotatable_object
from gameplay.rotatable_object import (
    cached_rotation,
    quantise_angle,
    turn_toward,
    wrap_angle,
)
from gameplay.towers import TowerFactory
from gameplay.towers.ground_tower import (
    AIM_AHEAD_PX,
    FIRING_TOLERANCE_DEG,
)
from gameplay.towers.turret_shape import turret_shape
from util.config_loader import parse_turn_rate
from util.constants import TICK_MS

MAP_WIDTH = 3008


class FakeEnemy:
    _next_id = 0

    def __init__(self, position, hp=10**9):
        FakeEnemy._next_id += 1
        self.id = FakeEnemy._next_id
        self.position = Vector2(position)
        self.hp = hp
        self.hits: list[int] = []

    def decrease_hp(self, damage, ctx=None, source=None, hit_from=None) -> None:
        self.hp -= damage
        self.hits.append(damage)


class FakeAudio:
    def play_sfx(self, path) -> None:
        pass


class FakeCtx:
    def __init__(self, enemies):
        self.enemies = enemies
        self.time_ms = 0.0


def make_tower(tower_config, assets, tower_type=1):
    return TowerFactory.create(
        tower_type, 5, 5, tower_config, assets, FakeAudio(), MAP_WIDTH
    )


def make_state(speed=1) -> GameState:
    gs = GameState(start_money=0, start_lives=10)
    gs.is_started = True
    gs.speed = speed
    return gs


def tick(tower, gs, enemies) -> None:
    """One fixed tick, as BattleSimulation runs it."""
    if gs.is_started:
        gs.time_ms += TICK_MS * gs.speed
    tower.update(gs, enemies)


# ── turn_toward() ────────────────────────────────────────────────────────────


def test_turn_toward_steps_by_at_most_the_max_step():
    assert turn_toward(0, 90, 10) == pytest.approx(10)
    assert turn_toward(0, -90, 10) == pytest.approx(-10)


def test_turn_toward_lands_on_the_target_once_within_reach():
    assert turn_toward(85, 90, 10) == pytest.approx(90)
    assert turn_toward(90, 90, 0) == pytest.approx(90)


def test_turn_toward_goes_the_short_way_across_the_seam():
    # 170 -> -170 is 20 degrees through 180, not 340 back through 0.
    assert turn_toward(170, -170, 5) == pytest.approx(175)
    assert turn_toward(175, -170, 10) == pytest.approx(-175)
    assert turn_toward(-170, 170, 5) == pytest.approx(-175)


def test_turn_toward_stays_wrapped():
    for current, target in ((179, -179), (-179, 179), (0, 180), (350, 10)):
        assert -180 <= turn_toward(current, target, 1) < 180


def test_turn_toward_hand_computed_values():
    # Worked by hand: the signed shortest difference, then one capped step.
    assert turn_toward(-170, 170, 30) == pytest.approx(170)  # 20 apart: lands
    assert turn_toward(-170, 170, 15) == pytest.approx(175)  # -185 wraps to 175
    assert turn_toward(10, -10, 4) == pytest.approx(6)  # down through 0
    # Exactly opposite: the difference wraps to -180, so it turns negative.
    assert turn_toward(-90, 90, 45) == pytest.approx(-135)
    assert turn_toward(135, -135, 100) == pytest.approx(-135)  # 90 apart: lands
    assert turn_toward(0, 0, 0) == pytest.approx(0)


def test_wrap_angle_hand_computed_values():
    assert wrap_angle(190) == pytest.approx(-170)
    assert wrap_angle(-190) == pytest.approx(170)
    assert wrap_angle(180) == pytest.approx(-180)
    assert wrap_angle(540) == pytest.approx(-180)
    assert wrap_angle(-180) == pytest.approx(-180)
    assert wrap_angle(359) == pytest.approx(-1)


def test_quantise_angle_hand_computed_values():
    # 2 degree steps, halves rounding up, wrapped to [-180, 180).
    assert quantise_angle(0.0) == 0
    assert quantise_angle(0.9) == 0
    assert quantise_angle(1.0) == 2
    assert quantise_angle(3.0) == 4
    assert quantise_angle(5.0) == 6
    assert quantise_angle(6.4) == 6
    assert quantise_angle(-0.9) == 0
    assert quantise_angle(-1.1) == -2
    assert quantise_angle(-3.0) == -2
    assert quantise_angle(179.0) == -180
    assert quantise_angle(-179.2) == -180
    assert quantise_angle(270.0) == -90


# ── the barrel in the game loop ──────────────────────────────────────────────


def test_barrel_turns_at_the_turn_rate_per_second_of_game_time(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))  # straight down: 90
    gs = make_state()
    tick(tower, gs, [enemy])
    start = tower.barrel_angle
    assert 0 < start < 90  # one tick of turning

    ticks = 10
    for _ in range(ticks):
        tick(tower, gs, [enemy])

    expected = tower.turn_rate * ticks * TICK_MS / 1000
    assert tower.barrel_angle - start == pytest.approx(expected)


def test_barrel_reaches_the_target_and_holds(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))
    gs = make_state()
    for _ in range(200):
        tick(tower, gs, [enemy])
    assert tower.barrel_angle == pytest.approx(90)


def test_pause_freezes_the_barrel(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))
    gs = make_state()
    tick(tower, gs, [enemy])
    frozen = tower.barrel_angle

    gs.is_started = False
    for _ in range(50):
        tick(tower, gs, [enemy])

    assert tower.barrel_angle == frozen


def test_speed_x4_turns_four_times_as_far_per_tick(tower_config, assets):
    turned = {}
    for speed in (1, 4):
        tower = make_tower(tower_config, assets)
        enemy = FakeEnemy(tower.position + Vector2(0, -50))  # up: -90
        gs = make_state(speed)
        tick(tower, gs, [enemy])
        turned[speed] = abs(tower.barrel_angle)
    assert turned[4] == pytest.approx(4 * turned[1])


def test_barrel_takes_the_short_way_across_the_seam(tower_config, assets):
    tower = make_tower(tower_config, assets)
    tower.barrel_angle = 170.0
    enemy = FakeEnemy(tower.position + Vector2(-50, -9))  # about -170
    gs = make_state()
    for _ in range(3):
        tick(tower, gs, [enemy])
        # Through 180, never back down through 0.
        assert abs(tower.barrel_angle) > 165


def test_barrel_keeps_turning_to_the_last_aim_without_a_target(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))
    gs = make_state()
    tick(tower, gs, [enemy])
    for _ in range(200):
        tick(tower, gs, [])  # it died: nothing in range
    assert tower.barrel_angle == pytest.approx(90)


def test_a_tower_that_never_aimed_keeps_its_sprite(tower_config, assets):
    tower = make_tower(tower_config, assets)
    gs = make_state()
    for _ in range(5):
        tick(tower, gs, [])
    assert tower.is_rotated is False


def test_the_drawn_sprite_keeps_its_center(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)  # no forward shift
    for angle in range(-180, 180, 7):
        tower.rotate_to_angle_cached(angle)
        assert tower.rect.center == (int(tower.position.x), int(tower.position.y))
        assert tower.rect.size == tower.image.get_size()


def test_rotated_images_are_cached(tower_config, assets):
    tower = make_tower(tower_config, assets)
    tower.rotate_to_angle_cached(32)
    first = tower.image
    tower.rotate_to_angle_cached(32.4)  # same step
    assert tower.image is first
    source = tower.images[None]
    assert cached_rotation(source, 10) is cached_rotation(source, 10)


def test_an_unchanged_step_is_not_redrawn(tower_config, assets, monkeypatch):
    tower = make_tower(tower_config, assets)
    tower.rotate_to_angle_cached(40)
    calls = []
    monkeypatch.setattr(
        rotatable_object,
        "cached_rotation",
        lambda source, rotation: calls.append(rotation) or source,
    )
    tower.rotate_to_angle_cached(40.3)  # same step: nothing to do
    assert calls == []
    tower.rotate_to_angle_cached(44)  # next step
    assert calls == [-44]


def test_the_rotation_cache_is_bounded(monkeypatch):
    import pygame

    monkeypatch.setattr(rotatable_object, "MAX_CACHED_ROTATIONS", 5)
    monkeypatch.setattr(
        rotatable_object, "_rotation_cache", type(rotatable_object._rotation_cache)()
    )
    source = pygame.Surface((8, 8), pygame.SRCALPHA)
    others = [pygame.Surface((8, 8), pygame.SRCALPHA) for _ in range(20)]
    kept = cached_rotation(source, 0)
    for i, other in enumerate(others):
        cached_rotation(other, 2 * i)
        cached_rotation(source, 0)  # used every time: stays cached
    assert len(rotatable_object._rotation_cache) == 5
    assert cached_rotation(source, 0) is kept
    assert (others[0], 0) not in rotatable_object._rotation_cache


def test_a_tower_built_mid_run_turns_rather_than_snaps(tower_config, assets):
    """A new tower's clock starts at 0; its first update must not count the
    whole run so far as turning time."""
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))  # 90 degrees away
    gs = make_state()
    gs.time_ms = 400_000.0
    tick(tower, gs, [enemy])
    one_tick = tower.turn_rate * TICK_MS / 1000
    assert tower.barrel_angle == pytest.approx(one_tick)


def test_upgrade_keeps_the_barrel_angle(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    enemy = FakeEnemy(tower.position + Vector2(0, 50))
    gs = make_state()
    for _ in range(200):
        tick(tower, gs, [enemy])
    tower.set_level(2)  # as upgrade() does
    assert tower.is_rotated is False
    tick(tower, gs, [enemy])
    assert tower.is_rotated is True
    assert tower.barrel_angle == pytest.approx(90)


# ── muzzle flashes and damage ────────────────────────────────────────────────


def test_muzzle_flash_starts_at_the_drawn_barrel_tip(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=3)  # single barrel
    tower.barrel_angle = 0.0
    target = FakeEnemy(tower.position + Vector2(0, 100))  # below, not along +x
    tower._shoot(target)
    flash = tower.bullets[0]
    assert flash.position.x == pytest.approx(
        tower.position.x + turret_shape(3, 1).flash_center
    )
    assert flash.position.y == pytest.approx(tower.position.y)
    assert flash.target is target


def first_shot(tower, gs, enemies, ticks=200) -> int | None:
    """The tick (1 is the first) on which `tower` fires, or None."""
    for n in range(1, ticks + 1):
        tick(tower, gs, enemies)
        if tower.bullets:
            return n
    return None


@pytest.mark.parametrize("tower_type", (1, 2, 3))
@pytest.mark.parametrize("speed", (1, 4))
def test_a_loaded_tower_fires_once_its_barrel_points_at_the_enemy(
    tower_config, assets, tower_type, speed
):
    tower = make_tower(tower_config, assets, tower_type)
    tower.last_reload_time = -(10**6)
    enemy = FakeEnemy(tower.position + Vector2(-120, 0))  # right behind it
    gs = make_state(speed)

    fired = first_shot(tower, gs, [enemy])

    step = tower.turn_rate * TICK_MS * speed / 1000
    assert fired == math.ceil((180 - FIRING_TOLERANCE_DEG) / step)
    off = abs(wrap_angle(tower.barrel_angle - 180))
    assert off <= FIRING_TOLERANCE_DEG


def test_a_tower_facing_its_enemy_fires_at_once(tower_config, assets):
    tower = make_tower(tower_config, assets)
    tower.last_reload_time = -(10**6)
    tower.barrel_angle = 90.0 - FIRING_TOLERANCE_DEG
    assert first_shot(tower, make_state(), [FakeEnemy(tower.position + (0, 50))]) == 1


def test_the_reload_starts_at_the_shot_not_before(tower_config, assets):
    """Waiting for the barrel saves up no shots."""
    tower = make_tower(tower_config, assets)
    tower.last_reload_time = -(10**6)
    gs = make_state()
    first_shot(tower, gs, [FakeEnemy(tower.position + Vector2(-50, 0))])
    assert tower.last_reload_time == gs.time_ms


def test_a_tower_turns_to_an_enemy_about_to_arrive_but_holds_fire(tower_config, assets):
    tower = make_tower(tower_config, assets)
    tower.last_reload_time = -(10**6)
    gs = make_state()
    enemy = FakeEnemy(tower.position + Vector2(0, tower.range + AIM_AHEAD_PX - 1))
    assert first_shot(tower, gs, [enemy]) is None
    assert tower.barrel_angle == pytest.approx(90)

    enemy.position = tower.position + Vector2(0, tower.range)
    assert first_shot(tower, gs, [enemy]) == 1  # no wait: it was tracked


def test_a_tower_ignores_an_enemy_farther_out(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(0, tower.range + AIM_AHEAD_PX + 1))
    assert first_shot(tower, make_state(), [enemy]) is None
    assert tower.aim_angle is None


def test_an_enemy_in_range_goes_before_a_nearer_one_in_no_range(tower_config, assets):
    """The cannon's blind spot: what stands in it is not aimed at either."""
    tower = make_tower(tower_config, assets, tower_type=3)
    close = FakeEnemy(tower.position + Vector2(-40, 0))
    arriving = FakeEnemy(tower.position + Vector2(0, tower.range + 10))
    tick(tower, make_state(), [close, arriving])
    assert tower.aim_angle == pytest.approx(90)


@pytest.mark.parametrize("tower_type, level", ((1, 1), (3, 1), (3, 2)))
def test_the_flash_stays_on_a_turning_barrel(tower_config, assets, tower_type, level):
    tower = make_tower(tower_config, assets, tower_type)
    tower.set_level(level)
    tower.barrel_angle = 0.0
    tower._shoot(FakeEnemy(tower.position + Vector2(120, 0)))
    flashes = list(tower.bullets)

    tower.barrel_angle = 50.0  # it turned to another enemy meanwhile
    for flash in flashes:
        flash._damage_dealt = True
        flash.update(FakeCtx([]))

    expected = [position for position, _ in tower._muzzle_positions()]
    for flash, position in zip(flashes, expected, strict=True):
        assert flash.position.distance_to(position) < 1e-6
        assert flash._rotation_key[1] == -50
        assert Vector2(flash.rect.center).distance_to(position) <= 1.5


def test_a_shot_deals_the_same_damage_wherever_it_waited(tower_config, assets):
    tower = make_tower(tower_config, assets)
    enemy = FakeEnemy(tower.position + Vector2(-50, 0))
    ctx = FakeCtx([enemy])
    first_shot(tower, make_state(), [enemy])
    for flash in list(tower.bullets):
        flash.update(ctx)
    assert enemy.hits == [tower.damage]


@pytest.mark.parametrize("tower_type, level", ((1, 1), (2, 3), (3, 2)))
@pytest.mark.parametrize("speed", (1, 4))
def test_a_tower_between_two_lanes_keeps_firing(
    tower_config, assets, tower_type, level, speed
):
    """The nearest enemy is on the other side every 0.15 s, faster than the
    barrel turns: the tower settles on one instead of swinging back and forth.
    It loses some shots; without settling, launchers and cannons lose over a quarter."""
    tower = make_tower(tower_config, assets, tower_type)
    tower.set_level(level)
    left = FakeEnemy(tower.position + Vector2(-120, 0))
    right = FakeEnemy(tower.position + Vector2(120, 0))
    gs = make_state(speed)
    shots = 0
    while gs.time_ms < 20_000:
        near, far = (left, right) if int(gs.time_ms / 150) % 2 else (right, left)
        near.position = (
            tower.position + (near.position - tower.position).normalize() * 120
        )
        far.position = (
            tower.position + (far.position - tower.position).normalize() * 121
        )
        tick(tower, gs, [left, right])
        shots += bool(tower.bullets)  # twin barrels flash twice per shot
        tower.bullets.clear()
    assert shots >= 0.75 * 20_000 / tower.speed


def test_a_settled_tower_drops_an_enemy_that_dies_or_leaves(tower_config, assets):
    for goes in ("dies", "leaves"):
        tower = make_tower(tower_config, assets)
        tower.last_reload_time = -(10**6)
        gs = make_state()
        first = FakeEnemy(tower.position + Vector2(-50, 0))
        other = FakeEnemy(tower.position + Vector2(0, 80))
        enemies = [first, other]
        tick(tower, gs, enemies)
        assert tower.bullets == []  # still turning to the first
        if goes == "dies":
            enemies.remove(first)
        else:
            first.position = tower.position + Vector2(-500, 0)
        assert first_shot(tower, gs, enemies) is not None
        assert tower.bullets[0].target is other


def test_light_turrets_turn_faster_than_heavy_ones(tower_config, assets):
    gun, missile, cannon = (make_tower(tower_config, assets, t) for t in (1, 2, 3))
    assert gun.turn_rate > missile.turn_rate > cannon.turn_rate
    # The slowest still follows the fastest enemy passing a tile away.
    assert cannon.turn_rate > 240


@pytest.mark.parametrize("rate", (None, 0, -90, "fast", True, 1.5))
def test_a_bad_turn_rate_is_rejected(rate):
    with pytest.raises(ValueError, match="turn_rate"):
        parse_turn_rate({"type": 1, "turn_rate": rate})
