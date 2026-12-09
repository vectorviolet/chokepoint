import pygame
from pygame.math import Vector2

from domain.game_state import GameState
from gameplay.rotatable_object import RotatableObject
from gameplay.towers import TowerFactory
from ui.tower_actions import (
    BTN_SIZE,
    SELL_BTN_OFFSET,
    UPGRADE_BTN_OFFSET,
    ActionButton,
    TowerActionButtons,
)
from gameplay.towers import PLANE_TYPE

GROUND_TYPE = 1
MAP_WIDTH = 3008


class IdentityCamera:
    """world_to_screen with zero offset/zoom -- screen coords == world
    coords, so hit-rect math in tests is just plain arithmetic."""

    def world_to_screen(self, world_pos) -> Vector2:
        return Vector2(world_pos)


def make_tower(tower_config, assets, tower_type=GROUND_TYPE, row=0, col=0):
    return TowerFactory.create(
        tower_type, row, col, tower_config, assets, audio=None, map_width=MAP_WIDTH
    )


def test_stats_come_from_tower_config(tower_config, assets):
    tower = make_tower(tower_config, assets)
    assert tower.range == tower_config.ranges[GROUND_TYPE - 1][0]
    assert tower.damage == tower_config.damages[GROUND_TYPE - 1][0]
    assert tower.speed == tower_config.speeds[GROUND_TYPE - 1][0]
    assert tower.max_level == tower_config.max_levels[GROUND_TYPE - 1]
    assert tower.buy_price == tower_config.prices[GROUND_TYPE - 1][0]


def test_plane_has_no_max_hp_and_ground_tower_does(tower_config, assets):
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)
    ground = make_tower(tower_config, assets, tower_type=GROUND_TYPE)

    assert plane.max_hp is None
    assert plane.hp is None
    assert ground.max_hp == tower_config.hps[GROUND_TYPE - 1][0]
    assert ground.hp == ground.max_hp


def test_decrease_hp_on_ground_tower_reduces_hp(tower_config, assets, ctx):
    tower = make_tower(tower_config, assets)
    start_hp = tower.hp

    tower.decrease_hp(10, ctx)

    assert tower.hp == start_hp - 10


def test_decrease_hp_on_plane_is_a_no_op(tower_config, assets, ctx):
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)
    plane.decrease_hp(9999, ctx)
    assert ctx.hits == []  # nothing applied, nothing shown
    assert plane.hp is None


def test_should_remove_once_hp_drops_to_zero_or_below(tower_config, assets, ctx):
    tower = make_tower(tower_config, assets)
    assert not tower.should_remove()

    tower.decrease_hp(tower.max_hp, ctx)
    assert tower.should_remove()


def test_plane_never_should_remove_from_hp(tower_config, assets, ctx):
    # Planes are invulnerable to Tank fire -- see Tank._nearest_tower, which
    # excludes max_hp=None towers from targeting entirely.
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)
    plane.decrease_hp(9999, ctx)
    assert not plane.should_remove()


def test_upgrade_price_is_the_next_levels_price(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)  # 3 levels
    assert tower.upgrade_price == tower_config.prices[2 - 1][1]


def _click_at(offset: Vector2, tower_position: Vector2) -> tuple:
    """A point safely inside the button rect anchored at tower_position + offset."""
    center = tower_position + offset + Vector2(BTN_SIZE[0] / 2, BTN_SIZE[1] / 2)
    return (center.x, center.y)


def test_upgrade_succeeds_on_a_hit_with_enough_money(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    gs = GameState(start_money=tower.upgrade_price, start_lives=10)

    assert tower.try_upgrade(gs)

    assert tower.level == 2
    assert gs.money == 0
    assert gs.selected_tower is tower
    assert tower.hp == tower.max_hp  # refilled on upgrade


def test_a_click_that_misses_both_buttons_hits_neither(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    buttons = TowerActionButtons(assets)
    camera = IdentityCamera()

    miss = (tower.position.x + 10_000, tower.position.y)

    assert buttons.button_at(tower, miss, camera) is None
    assert not buttons.hits_button(tower, miss, camera)


def test_the_buttons_hit_areas_are_where_they_are_drawn(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)  # upgradable
    buttons = TowerActionButtons(assets)
    camera = IdentityCamera()

    upgrade = _click_at(UPGRADE_BTN_OFFSET, tower.position)
    sell = _click_at(SELL_BTN_OFFSET, tower.position)

    assert buttons.button_at(tower, upgrade, camera) is ActionButton.UPGRADE
    assert buttons.button_at(tower, sell, camera) is ActionButton.SELL


def test_upgrade_does_nothing_when_money_is_insufficient(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    gs = GameState(start_money=tower.upgrade_price - 1, start_lives=10)
    camera = IdentityCamera()

    assert not tower.try_upgrade(gs)

    assert tower.level == 1
    assert gs.money == tower.upgrade_price - 1
    # The click on the button is still a hit on it (it selects nothing else).
    upgrade = _click_at(UPGRADE_BTN_OFFSET, tower.position)
    assert TowerActionButtons(assets).hits_button(tower, upgrade, camera)


def test_upgrade_does_nothing_at_max_level(tower_config, assets):
    tower = make_tower(
        tower_config, assets, tower_type=GROUND_TYPE
    )  # 1 level, already maxed
    gs = GameState(start_money=1_000_000, start_lives=10)
    camera = IdentityCamera()

    assert not tower.try_upgrade(gs)

    assert tower.level == 1
    assert gs.money == 1_000_000
    # A maxed tower has no upgrade hit area.
    upgrade = _click_at(UPGRADE_BTN_OFFSET, tower.position)
    assert not TowerActionButtons(assets).hits_button(tower, upgrade, camera)


def test_sell_refunds_money_and_removes_tower_when_selected(tower_config, assets):
    tower = make_tower(tower_config, assets)
    towers = [tower]
    gs = GameState(start_money=0, start_lives=10)
    gs.selected_tower = tower

    assert tower.sell(gs, towers)

    assert gs.money == tower.sell_price
    assert tower not in towers


def test_sell_does_nothing_when_tower_is_not_selected(tower_config, assets):
    tower = make_tower(tower_config, assets)
    towers = [tower]
    gs = GameState(start_money=0, start_lives=10)
    gs.selected_tower = None

    assert not tower.sell(gs, towers)

    assert gs.money == 0
    assert tower in towers


def test_a_destroyed_tower_cannot_be_sold_for_a_refund(tower_config, assets):
    tower = make_tower(tower_config, assets)
    towers = [tower]
    gs = GameState(start_money=0, start_lives=10)
    gs.selected_tower = tower
    tower.hp = 0  # a tank shell took the last HP; the battle hasn't removed it yet

    assert not tower.sell(gs, towers)

    assert gs.money == 0
    assert tower in towers


def test_a_destroyed_tower_cannot_be_upgraded(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    gs = GameState(start_money=1_000_000, start_lives=10)
    tower.hp = 0

    assert not tower.try_upgrade(gs)

    assert tower.level == 1
    assert tower.hp == 0
    assert gs.money == 1_000_000


def test_a_destroyed_tower_has_no_action_buttons_to_hit_or_draw(tower_config, assets):
    import pygame
    from pygamine import Camera

    camera = Camera(pygame.Rect(0, 0, 800, 600), 3008, 2176)
    gs = GameState(start_money=1_000_000, start_lives=10)
    tower = make_tower(tower_config, assets, tower_type=2, row=4, col=4)
    standing = pygame.Surface((800, 600))
    standing.fill((1, 2, 3))
    buttons = TowerActionButtons(assets)
    buttons.draw(standing, tower, gs, camera)
    sell = buttons.sell_rect(tower, camera)
    assert buttons.hits_button(tower, sell.center, camera)
    assert any(
        standing.get_at(p)[:3] != (1, 2, 3)
        for p in [(x, sell.centery) for x in range(sell.left, sell.right)]
    )

    tower.hp = 0
    destroyed = pygame.Surface((800, 600))
    destroyed.fill((1, 2, 3))
    buttons.draw(destroyed, tower, gs, camera)

    assert not buttons.hits_button(tower, sell.center, camera)
    assert not buttons.hits_button(
        tower, buttons.upgrade_rect(tower, camera).center, camera
    )
    blank = pygame.Surface((800, 600))
    blank.fill((1, 2, 3))
    assert pygame.image.tobytes(destroyed, "RGB") == pygame.image.tobytes(blank, "RGB")


# ── sell price ───────────────────────────────────────────────────────────────


def test_sell_price_refunds_seventy_percent_of_everything_spent(tower_config, assets):
    from gameplay.towers.base_tower import SELL_REFUND

    missile_prices = tower_config.prices[1]
    tower = make_tower(tower_config, assets, tower_type=2)

    assert SELL_REFUND == 0.7
    assert tower.sell_price == int(missile_prices[0] * 0.7)

    tower.level = 3
    assert tower.sell_price == int(sum(missile_prices[:3]) * 0.7)


def test_selected_tower_ui_draws_upgrade_and_sell_buttons(tower_config, assets):
    import pygame
    from pygamine import Camera

    camera = Camera(pygame.Rect(0, 0, 800, 600), 3008, 2176)
    surface = pygame.Surface((800, 600))
    gs = GameState(start_money=0, start_lives=10)

    upgradable = make_tower(tower_config, assets, tower_type=2, row=4, col=4)
    buttons = TowerActionButtons(assets)
    buttons.draw(surface, upgradable, gs, camera)
    upgradable.draw_range(surface, camera)

    maxed = make_tower(tower_config, assets, tower_type=1, row=4, col=6)
    buttons.draw(surface, maxed, gs, camera)  # shows the MAX badge instead


# ── set_level and the rules without a click ─────────────────────────────────


def test_set_level_sets_the_level_the_sprite_and_refills_the_hp(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    tower.hp = 1

    tower.set_level(2)

    assert tower.level == 2
    assert tower.hp == tower.max_hp == tower_config.hps[2 - 1][1]
    sprite = RotatableObject(
        assets.image_path("tower_2_lvl2"), Vector2()
    ).require_image()
    assert pygame.image.tobytes(tower.require_image(), "RGBA") == pygame.image.tobytes(
        sprite, "RGBA"
    )


def test_set_level_on_a_plane_leaves_its_hp_none(tower_config, assets):
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)

    plane.set_level(2)

    assert plane.level == 2
    assert plane.hp is None


def test_the_factory_builds_a_tower_at_a_higher_level_with_full_hp(
    tower_config, assets
):
    tower = TowerFactory.create(
        2, 0, 0, tower_config, assets, audio=None, map_width=MAP_WIDTH, level=3
    )

    assert tower.level == 3
    assert tower.hp == tower.max_hp == tower_config.hps[2 - 1][2]


def test_try_upgrade_pays_the_price_of_the_level_it_had(tower_config, assets):
    tower = make_tower(tower_config, assets, tower_type=2)
    price = tower.upgrade_price
    gs = GameState(start_money=price + 7, start_lives=10)

    assert tower.try_upgrade(gs)

    assert gs.money == 7
    assert tower.level == 2


def test_try_upgrade_is_refused_for_a_plane(tower_config, assets):
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)
    gs = GameState(start_money=1_000_000, start_lives=10)

    assert not plane.try_upgrade(gs)

    assert plane.level == 1
    assert gs.money == 1_000_000
    assert gs.selected_tower is None


def test_a_plane_cannot_be_sold(tower_config, assets):
    plane = make_tower(tower_config, assets, tower_type=PLANE_TYPE)
    towers = [plane]
    gs = GameState(start_money=0, start_lives=10)
    gs.selected_tower = plane

    assert not plane.sell(gs, towers)

    assert plane in towers
    assert gs.money == 0
    buttons = TowerActionButtons(assets)
    assert not buttons.hits_button(plane, plane.position, IdentityCamera())
