"""F2's world borders and F1's counts (#224): the boxes match the pixels the
game draws, the radii are the game's own constants, only the hovered and the
selected tower get range circles, nothing is drawn on menus or under popups,
and drawing the borders changes no game state."""

import inspect
import random
from functools import partial

import pygame
import pytest
from pygame.math import Vector2

import app.game
from app.game import Game
from domain.game_state import GameState
from gameplay.combat.enemy import Enemy
from gameplay.combat.projectile import Bomb, MuzzleFlash, Projectile
from gameplay.combat.tank import Tank, TankBullet, TankMuzzleFlash
from gameplay.combat.tower_placement import (
    ENEMY_CLICK_PADDING,
    click_rect,
    tile_rect,
)
from gameplay.towers import PLANE_TYPE, GroundTower, PlaneTower, TowerFactory
from pygamine import Camera, Debug, SaveStore
from ui import debug_borders
from ui.debug_borders import (
    AREA_COLOR,
    CLICK_COLOR,
    HOVER_COLOR,
    RANGE_COLOR,
    SPRITE_COLOR,
    click_area,
    count_lines,
    entity_box,
    extra_boxes,
    shot_radius,
)
from util.constants import TILE_SIZE

MAP_WIDTH = 3008
SIZE = (1920, 1080)
# The box is the scaled image blitted by Camera.draw(), so it is exact; the
# drawn pixels may sit inside it (a sprite's own transparent margin), never
# outside. The tolerance is for the antialiased edge of a rotated sprite.
EDGE_TOLERANCE = 1
SCALES = (1.0, 0.5, 2.0)  # zoom 1, and the camera's default minimum and maximum
TANK = 5


class Silent:
    def play_sfx(self, path) -> None:
        pass


def make_camera(scale: float, around, shift=(0, 0)) -> Camera:
    """A camera at `scale` with the world point `around` near the screen's
    middle, then moved by `shift` screen px (a camera that has scrolled)."""
    camera = Camera(pygame.Rect(0, 0, *SIZE), 4000, 3000)
    camera.scale = scale
    camera._offset.update(
        SIZE[0] / 2 - around[0] * scale + shift[0],
        SIZE[1] / 2 - around[1] * scale + shift[1],
    )
    return camera


def ground_tower(tower_config, assets, tower_type=1, row=10, col=20, level=1):
    tower = TowerFactory.create(
        tower_type, row, col, tower_config, assets, Silent(), MAP_WIDTH
    )
    tower.level = level
    return tower


def plane(tower_config, assets):
    return TowerFactory.create(
        PLANE_TYPE, 10, 20, tower_config, assets, Silent(), MAP_WIDTH
    )


def enemy(assets, enemy_type=1, at=(700, 500)):
    walker = Enemy(
        1, enemy_type, 1, [Vector2(at), Vector2(at) + Vector2(400, 0)], assets
    )
    return walker


def tank(assets, at=(700, 500)):
    return Tank(1, TANK, 1, [Vector2(at), Vector2(at) + Vector2(400, 0)], assets)


def drawn_pixels(draw) -> pygame.Rect:
    """What `draw(surface)` painted on an empty surface: its bounding rect."""
    surface = pygame.Surface(SIZE, pygame.SRCALPHA)
    draw(surface)
    return surface.get_bounding_rect(min_alpha=1)


def draw_tower(tower, camera):
    state = GameState(start_money=0, start_lives=1)
    return lambda surface: tower.draw(state, camera, surface)


def draw_enemy(unit, camera):
    def draw(surface):
        camera.draw(surface, unit)
        if isinstance(unit, Tank):
            unit.draw_muzzle(surface, camera)

    return draw


def draw_shot(shot, camera):
    return lambda surface: camera.draw(surface, shot)


def parts(entity, camera):
    """(name, image, box, draw) for each part `entity` is drawn with: the
    box is the module's own, `draw(surface)` paints that part alone the way
    the battle does."""
    boxes = [entity_box(camera, entity), *extra_boxes(camera, entity)]
    found = [("sprite", entity.image, boxes[0], lambda s: camera.draw(s, entity))]
    if isinstance(entity, GroundTower):
        found.append(
            (
                "platform",
                entity.platform.image,
                boxes[1],
                lambda s: camera.draw(s, entity.platform),
            )
        )
    elif isinstance(entity, PlaneTower):
        found.append(
            (
                "shadow",
                entity.shadow_image(),
                boxes[1],
                lambda s: s.blit(
                    camera.scale_image(entity.shadow_image()),
                    entity.shadow_screen_pos(camera),
                ),
            )
        )
    elif isinstance(entity, Tank):
        found.append(
            (
                "turret",
                entity.muzzle_image,
                boxes[1],
                lambda s: entity.draw_muzzle(s, camera),
            )
        )
    assert len(found) == len(boxes)
    return found


PART_TOLERANCE = 2  # px: nearest-neighbor scaling and rotated edges


def check_part(name, image, box, draw, scale):
    """The part drawn alone puts its visible pixels exactly where the box says:
    the image's own opaque area, scaled, offset by the box's corner."""
    visible = image.get_bounding_rect(min_alpha=1)
    expected = pygame.Rect(
        box.left + visible.left * scale,
        box.top + visible.top * scale,
        visible.width * scale,
        visible.height * scale,
    )
    drawn = drawn_pixels(draw)
    for edge in ("left", "top", "right", "bottom"):
        assert abs(getattr(drawn, edge) - getattr(expected, edge)) <= PART_TOLERANCE, (
            f"{name} at zoom {scale}: drawn {drawn}, box {box} puts it at {expected}"
        )


def check(entity, camera, draw):
    for name, image, box, part_draw in parts(entity, camera):
        check_part(name, image, box, part_draw, camera.scale)
    boxes = [entity_box(camera, entity), *extra_boxes(camera, entity)]
    pixels = drawn_pixels(draw)
    union = boxes[0].unionall(boxes[1:])
    # The real draw path paints nothing outside the boxes.
    assert union.inflate(2 * EDGE_TOLERANCE, 2 * EDGE_TOLERANCE).contains(pixels), (
        f"{type(entity).__name__} at zoom {camera.scale}: drawn {pixels}, boxes {union}"
    )


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("offset", [(0, 0), (-300, -120)])  # the camera moved
@pytest.mark.parametrize("tower_type", [1, 2, 3, 4])
def test_a_ground_tower_box_matches_what_is_drawn(
    tower_config, assets, scale, offset, tower_type
):
    tower = ground_tower(tower_config, assets, tower_type, level=2)
    camera = make_camera(scale, tower.position, offset)
    tower.rotate_to_angle_cached(37)  # a turned barrel: the sprite is rotated
    check(tower, camera, draw_tower(tower, camera))


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("level", [1, 2])
def test_a_plane_box_includes_its_shadow(tower_config, assets, scale, level):
    tower = plane(tower_config, assets)
    camera = make_camera(scale, tower.position)
    tower.level = level
    tower.load(assets.image_path(f"tower_{tower.tower_type}_lvl{level}"))
    check(tower, camera, draw_tower(tower, camera))


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("kind", [1, 2, 3, 4, TANK, 6])
def test_an_enemy_box_matches_what_is_drawn(assets, scale, kind):
    unit = (
        Tank(1, kind, 1, [Vector2(700, 500), Vector2(900, 500)], assets)
        if kind in (TANK, 6)
        else enemy(assets, kind)
    )
    camera = make_camera(scale, unit.position, (-100, 0))
    unit.rotate_to_angle(33)
    if isinstance(unit, Tank):
        unit._aim_at(unit.position + Vector2(-50, 90))  # the turret turns on its own
    check(unit, camera, draw_enemy(unit, camera))


def a_shot_of_each_kind(tower_config, assets):
    """One shot of every class, away from the map's edges."""
    shots = {}
    missile_tower = ground_tower(tower_config, assets, 2)
    target = enemy(assets)
    shots["missile"] = Projectile(target, missile_tower)
    shots["muzzle flash"] = MuzzleFlash(
        target, ground_tower(tower_config, assets, 1), Vector2(700, 500), True, 40
    )
    plane_tower = plane(tower_config, assets)
    shots["bomb"] = Bomb(plane_tower, Vector2(5, 0))
    gunner = tank(assets)
    shots["shell"] = TankBullet(gunner, missile_tower, Vector2(700, 500))
    shots["tank flash"] = TankMuzzleFlash(gunner, Vector2(700, 500), 120)
    return shots


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize(
    "kind", ["missile", "muzzle flash", "bomb", "shell", "tank flash"]
)
def test_a_shot_box_matches_what_is_drawn(tower_config, assets, scale, kind):
    shot = a_shot_of_each_kind(tower_config, assets)[kind]
    shot.position = Vector2(700, 500)
    shot.rect.center = shot.position
    camera = make_camera(scale, shot.position, (-50, -50))
    check(shot, camera, draw_shot(shot, camera))


def test_a_missile_box_is_its_whole_surface_with_the_trail_flame(tower_config, assets):
    # The missile's surface is padded by the flame's width on both sides, so
    # its box is wider than the pixels (the flame trails one side only). The
    # box is what the game blits and rotates, so that is what is shown.
    missile = a_shot_of_each_kind(tower_config, assets)["missile"]
    camera = make_camera(1.0, missile.position)
    box = entity_box(camera, missile)
    assert box.size == missile.image.get_size() == missile.rect.size
    assert box.width > missile.image.get_bounding_rect(min_alpha=1).width


# ── the areas are the game's own numbers ────────────────────────────────────


def test_a_missile_and_a_shell_use_their_explosion_distance(tower_config, assets):
    shots = a_shot_of_each_kind(tower_config, assets)
    assert shot_radius(shots["missile"]) == Projectile.EXPLODE_DISTANCE
    assert shot_radius(shots["shell"]) == TankBullet.EXPLODE_DISTANCE


def test_a_bomb_uses_its_splash_radius(tower_config, assets):
    bomb = a_shot_of_each_kind(tower_config, assets)["bomb"]
    assert shot_radius(bomb) == bomb.radius == bomb.tower.range


def test_muzzle_flashes_have_no_area(tower_config, assets):
    shots = a_shot_of_each_kind(tower_config, assets)
    assert shot_radius(shots["muzzle flash"]) is None
    assert shot_radius(shots["tank flash"]) is None


def test_the_radius_is_the_distance_the_game_explodes_at(tower_config, assets):
    # Not just the constant: a missile just inside the radius explodes, just
    # outside it does not, so the circle is where the game acts.
    from conftest import FakeContext

    for distance, explodes in (
        (shot_radius_of_missile() - 1, True),
        (shot_radius_of_missile() + 1, False),
    ):
        ctx = FakeContext()
        tower = ground_tower(tower_config, assets, 2)
        target = enemy(assets)
        target.position = Vector2(1000, 1000)
        ctx.enemies.append(target)
        missile = Projectile(target, tower)
        missile.position = target.position - Vector2(distance, 0)
        tower.bullets.append(missile)
        missile.update(ctx)
        assert (missile not in tower.bullets) is explodes


def shot_radius_of_missile() -> float:
    return Projectile.EXPLODE_DISTANCE


# ── click areas ─────────────────────────────────────────────────────────────


def test_click_areas_are_the_placement_controllers_own(tower_config, assets):
    walker = enemy(assets)
    assert click_area(walker) == click_rect(walker.rect)
    assert click_area(walker) == walker.rect.inflate(
        2 * ENEMY_CLICK_PADDING, 2 * ENEMY_CLICK_PADDING
    )
    tower = ground_tower(tower_config, assets, row=4, col=7)
    assert (
        click_area(tower)
        == tile_rect(4, 7)
        == pygame.Rect(7 * TILE_SIZE, 4 * TILE_SIZE, TILE_SIZE, TILE_SIZE)
    )
    flyer = plane(tower_config, assets)
    assert click_area(flyer) == click_rect(flyer.sprite_rect())


@pytest.fixture
def game(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (400, 300))
    g = Game(seed=7)
    g._start_new_game()
    g.wave_manager = None
    g.game_state.is_started = True
    return g


def add_tower(game, tower_type, row, col):
    tower = TowerFactory.create(
        tower_type,
        row,
        col,
        game.tower_config
        if hasattr(game, "tower_config")
        else game.tower_controller._tower_config,
        game.assets,
        game.audio,
        game.map_width,
    )
    game.towers.append(tower)
    return tower


def add_enemy(game, at, enemy_type=1):
    walker = Enemy(
        len(game.enemies) + 1,
        enemy_type,
        1,
        [Vector2(at), Vector2(at) + Vector2(300, 0)],
        game.assets,
    )
    game.enemies.append(walker)
    return walker


def screen_of(game, world):
    return tuple(int(v) for v in game.camera.world_to_screen(world))


def clickable(game, point):
    """The click at `point` (screen) picks this, through the real controller."""
    return game.tower_controller.object_at(point)


def test_the_click_area_edges_pick_the_enemy_and_the_first_pixel_beyond_does_not(
    game,
):
    # A Rect's right and bottom are the first pixels outside it.
    game.camera.center_on((1500, 1000))
    walker = add_enemy(game, (1500, 1000))
    area = click_area(walker)
    picked = game.tower_controller.get_clicked_enemy
    for inside, outside in (
        ((area.right - 1, area.centery), (area.right, area.centery)),
        ((area.centerx, area.bottom - 1), (area.centerx, area.bottom)),
        ((area.left, area.centery), (area.left - 1, area.centery)),
        ((area.centerx, area.top), (area.centerx, area.top - 1)),
    ):
        assert picked(screen_of(game, inside)) is walker
        assert picked(screen_of(game, outside)) is None


class OneTowerBattle:
    def __init__(self, tower):
        self.towers = [tower]
        self.enemies: list = []

    def shots(self):
        return iter(())


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("tower_type", [1, 3])
def test_a_ground_towers_click_area_stays_visible_under_its_green_boxes(
    tower_config, assets, scale, tower_type
):
    # The tile is as big as the platform's box, so the two outlines coincide:
    # the shared edge alternates the two colors, on the tile's real edge.
    tower = ground_tower(tower_config, assets, tower_type)
    camera = make_camera(scale, tower.position)
    surface = pygame.Surface(SIZE)
    area = pygame.Rect(0, 0, SIZE[0], SIZE[1])
    debug_borders.draw_world_borders(
        surface, camera, OneTowerBattle(tower), area, None, None
    )
    tile = debug_borders.world_to_screen_rect(camera, click_area(tower))
    perimeter = 2 * (tile.width + tile.height) - 4

    def pixels_of(color):
        return {
            (x, y)
            for x in range(tile.left - 3, tile.right + 3)
            for y in range(tile.top - 3, tile.bottom + 3)
            if surface.get_at((x, y))[:3] == tuple(pygame.Color(color))[:3]
        }

    cyan, green = pixels_of(CLICK_COLOR), pixels_of(SPRITE_COLOR)
    on_edge = lambda p: (  # noqa: E731
        tile.inflate(2, 2).collidepoint(p) and not tile.inflate(-4, -4).collidepoint(p)
    )
    assert len(cyan) >= perimeter * 0.25  # visible, not covered
    assert len([p for p in green if on_edge(p)]) >= perimeter * 0.25  # and so is green
    assert all(on_edge(p) for p in cyan)  # the cyan marks the real edge


def test_the_tile_picks_a_ground_tower_and_the_next_tile_does_not(game):
    game.camera.center_on((1500, 1000))
    tower = add_tower(game, 1, 10, 20)
    tile = click_area(tower)
    picked = game.tower_controller._tower_on_tile
    assert picked(10, 20) is tower
    inside = game.camera.screen_to_world(
        screen_of(game, tile.bottomright - Vector2(2, 2))
    )
    assert picked(int(inside.y // TILE_SIZE), int(inside.x // TILE_SIZE)) is tower
    assert picked(10, 21) is None


def test_object_at_picks_in_click_order_and_changes_nothing(game, tower_config):
    game.camera.center_on((1500, 1000))
    tower = add_tower(game, 1, 15, 25)
    spot = Vector2(tile_rect(15, 25).center)
    walker = add_enemy(game, spot)
    point = screen_of(game, spot)
    state = (game.game_state.selected_tower, game.game_state.selected_enemy)
    assert game.tower_controller.object_at(point) is walker  # over the tower
    flyer = add_tower(game, PLANE_TYPE, 15, 25)
    flyer.position = Vector2(spot)
    flyer.rect.center = flyer.position
    assert game.tower_controller.object_at(point) is flyer  # over both
    assert (game.game_state.selected_tower, game.game_state.selected_enemy) == state
    game.towers.remove(flyer)
    game.enemies.remove(walker)
    assert game.tower_controller.object_at(point) is tower


def test_object_at_is_none_over_the_selected_towers_sell_and_upgrade_buttons(game):
    from ui.tower_actions import BTN_SIZE, SELL_BTN_OFFSET, UPGRADE_BTN_OFFSET

    game.camera.center_on((1500, 1000))
    tower = add_tower(game, 2, 15, 25)  # upgradable: it has both buttons
    game.camera.center_on(tower.position)
    for offset in (SELL_BTN_OFFSET, UPGRADE_BTN_OFFSET):
        # The buttons' offsets are screen pixels, whatever the zoom.
        spot = (
            game.camera.world_to_screen(tower.position) + offset + Vector2(BTN_SIZE) / 2
        )
        point = (int(spot.x), int(spot.y))
        behind = add_enemy(game, game.camera.screen_to_world(point))
        game.game_state.selected_tower = None
        assert game.tower_controller.object_at(point) is behind  # not selected
        game.game_state.selected_tower = tower
        assert game.tower_actions.hits_button(tower, point, game.camera)
        assert game.tower_controller.object_at(point) is None  # a click sells
        game.enemies.remove(behind)


def test_object_at_is_none_over_the_hud_and_while_placing(game):
    hud = game.panel_manager["game"]["control_panel_bg"].rect.center
    assert game.tower_controller.object_at(hud) is None
    game.camera.center_on((1500, 1000))
    add_enemy(game, (1500, 1000))
    point = screen_of(game, (1500, 1000))
    assert game.tower_controller.object_at(point) is not None
    game.tower_controller.buying_tower_type = 1
    assert game.tower_controller.object_at(point) is None


# ── what a frame draws ──────────────────────────────────────────────────────


def colors_on_screen(game, color) -> int:
    pixels = pygame.surfarray.pixels3d(game.window)
    wanted = tuple(pygame.Color(color))[:3]
    count = int(((pixels == wanted).all(axis=2)).sum())
    del pixels
    return count


@pytest.fixture
def battle(game):
    game.camera.center_on((1500, 1000))
    return game


def frame(game):
    """The draw half of Application._frame() (the mouse stays where a test
    put it)."""
    game.draw()
    if game._show_debug_borders or game._is_in_debug_mode:
        game._draw_debug_overlays()


def test_f2_outlines_sprites_in_a_battle_and_f2_off_draws_none(battle):
    walker = add_enemy(battle, (1500, 1000))
    battle.mouse.position = (5, 5)
    frame(battle)
    assert colors_on_screen(battle, SPRITE_COLOR) < 50  # the field's own greens
    baseline = colors_on_screen(battle, SPRITE_COLOR)
    battle._show_debug_borders = True
    frame(battle)
    assert colors_on_screen(battle, SPRITE_COLOR) > baseline + 20
    assert colors_on_screen(battle, CLICK_COLOR) > 20
    assert walker in battle.enemies


@pytest.fixture
def outlines(monkeypatch):
    """Every Debug.draw_rect()/draw_circle() call of a frame, as
    {argument name: value} dicts, still drawn."""
    calls: dict[str, list[dict]] = {"rect": [], "circle": []}
    for kind in calls:
        original = getattr(Debug, f"draw_{kind}")
        signature = inspect.signature(original)

        def spy(*args, _original=original, _signature=signature, _kind=kind, **kw):
            bound = _signature.bind(*args, **kw)
            bound.apply_defaults()
            calls[_kind].append(dict(bound.arguments))
            _original(*args, **kw)

        monkeypatch.setattr(Debug, f"draw_{kind}", staticmethod(spy))
    return calls


def range_circles(outlines) -> list[dict]:
    return [c for c in outlines["circle"] if c["color"] == RANGE_COLOR]


def test_range_circles_only_for_the_hovered_and_the_selected_tower(battle, outlines):
    battle._show_debug_borders = True
    a = add_tower(battle, 1, 15, 25)
    add_tower(battle, 1, 15, 30)
    c = add_tower(battle, 1, 15, 35)
    battle.mouse.position = screen_of(battle, tile_rect(15, 25).center)

    frame(battle)
    assert [x["label"] for x in range_circles(outlines)] == [f"range {a.range}"]

    outlines["circle"].clear()
    battle.game_state.selected_tower = c
    frame(battle)
    centers = {tuple(map(round, x["center"])) for x in range_circles(outlines)}
    assert centers == {
        tuple(map(round, battle.camera.world_to_screen(t.position))) for t in (a, c)
    }

    outlines["circle"].clear()
    battle.game_state.selected_tower = a  # hovered and selected: one circle
    frame(battle)
    assert len(range_circles(outlines)) == 1


def test_a_circle_is_scaled_by_the_zoom(battle, outlines):
    battle._show_debug_borders = True
    tower = add_tower(battle, 1, 15, 25)
    battle.camera.scale = 1.5
    battle.camera.center_on(tower.position)
    battle.mouse.position = screen_of(battle, tower.position)
    frame(battle)
    (circle,) = range_circles(outlines)
    assert circle["radius"] == pytest.approx(tower.range * 1.5)


def test_the_cannons_blind_spot_is_an_inner_circle(battle, outlines):
    battle._show_debug_borders = True
    cannon = add_tower(battle, 3, 15, 25)
    assert cannon.min_range > 0  # the heavy cannon has a blind spot
    battle.mouse.position = screen_of(battle, tile_rect(15, 25).center)
    frame(battle)
    assert [x["label"] for x in range_circles(outlines)] == [
        f"range {cannon.range}",
        f"blind spot {cannon.min_range}",
    ]


def test_a_plane_shows_its_splash_radius(battle, outlines):
    battle._show_debug_borders = True
    flyer = add_tower(battle, PLANE_TYPE, 15, 25)
    battle.game_state.selected_tower = flyer
    frame(battle)
    assert [x["label"] for x in range_circles(outlines)] == [f"splash {flyer.range}"]


def test_the_label_names_the_hovered_object_only(battle, outlines):
    battle._show_debug_borders = True
    walker = add_enemy(battle, (1500, 1000), 2)
    add_enemy(battle, (1300, 1000), 3)
    battle.mouse.position = screen_of(battle, walker.position)
    frame(battle)
    labels = [
        c["label"] for c in outlines["rect"] if c["label"] and c["color"] == HOVER_COLOR
    ]
    assert labels == [f"Enemy 2 HP {walker.hp}/{walker.max_hp}"]


def test_a_circle_is_drawn_around_every_missile_and_bomb_in_flight(battle, outlines):
    battle._show_debug_borders = True
    tower = add_tower(battle, 2, 15, 25)
    walker = add_enemy(battle, (1500, 1000))
    tower.bullets.append(Projectile(walker, tower))
    flyer = add_tower(battle, PLANE_TYPE, 15, 30)
    flyer.bullets.append(Bomb(flyer, Vector2(5, 0)))
    battle.mouse.position = (5, 5)
    frame(battle)
    radii = [c["radius"] for c in outlines["circle"] if c["color"] == AREA_COLOR]
    scale = battle.camera.scale
    assert sorted(radii) == sorted(
        [Projectile.EXPLODE_DISTANCE * scale, flyer.range * scale]
    )


def test_nothing_is_drawn_for_the_world_under_a_popup(battle):
    battle._show_debug_borders = True
    add_enemy(battle, (1500, 1000))
    calls = []
    original = debug_borders.draw_world_borders
    app.game.draw_world_borders = lambda *a, **k: calls.append(1)
    try:
        frame(battle)
        assert calls == [1]
        battle._open_pause_menu()
        frame(battle)
        assert calls == [1]
    finally:
        app.game.draw_world_borders = original


def test_nothing_is_drawn_for_the_world_on_menus(battle, monkeypatch):
    battle._show_debug_borders = True
    calls = []
    monkeypatch.setattr(app.game, "draw_world_borders", lambda *a, **k: calls.append(1))
    battle.panel_manager.current_panel = "main_menu"
    frame(battle)
    assert calls == []


# ── F1 ──────────────────────────────────────────────────────────────────────


def test_the_counts_include_orphans_and_leave_out_muzzle_flashes(game):
    add_tower(game, 1, 15, 25)
    missile_tower = add_tower(game, 2, 15, 27)
    add_tower(game, PLANE_TYPE, 15, 29)
    walker = add_enemy(game, (1500, 1000))
    game.towers[0].bullets.append(
        MuzzleFlash(walker, game.towers[0], Vector2(0, 0), True, 0)
    )
    missile_tower.bullets.append(Projectile(walker, missile_tower))
    assert count_lines(game) == [
        "Enemies: 1",
        "Towers: 2 ground, 1 planes",
        "Shots in flight: 1",
    ]
    game.towers.remove(missile_tower)
    game._tower_sold(missile_tower, 1)  # its missile flies on as an orphan
    assert len(game.orphan_shots) == 1
    assert count_lines(game)[2] == "Shots in flight: 1"


def test_debug_lines_are_only_for_a_battle(game):
    assert game.debug_lines()[0].startswith("Enemies")
    game.panel_manager.current_panel = "main_menu"
    assert game.debug_lines() == []


def test_the_info_block_has_no_play_button(game, monkeypatch):
    shown = []
    monkeypatch.setattr(
        Debug, "draw", staticmethod(lambda surface, font, info: shown.append(info))
    )
    game._is_in_debug_mode = True
    game.draw_debug()
    assert [entry[0] for entry in shown[0]] == ["Mouse Info:", "Camera Info:"]


def test_the_debug_font_is_cached(monkeypatch):
    created = []
    real = pygame.font.SysFont
    monkeypatch.setattr(
        pygame.font, "SysFont", lambda *a, **k: created.append(a) or real(*a, **k)
    )
    first = Debug.get_font("Consolas", 20, system=True)
    second = Debug.get_font("Consolas", 20, system=True)
    assert first is second
    assert len(created) <= 1


# ── the real keys, and no side effects ──────────────────────────────────────


def press(key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))


def test_f1_and_f2_toggle_through_the_event_path(game):
    assert not game._show_debug_borders and not game._is_in_debug_mode
    press(pygame.K_F2)
    game._handle_events()
    assert game._show_debug_borders and not game._is_in_debug_mode
    press(pygame.K_F1)
    game._handle_events()
    assert game._is_in_debug_mode
    press(pygame.K_F2)
    game._handle_events()
    assert not game._show_debug_borders


def run_battle(seed, borders):
    """A short seeded battle; returns what it ended with."""
    random.seed(seed)
    game = Game(seed=seed)
    game._start_new_game()
    game.game_state.is_started = True
    game._show_debug_borders = borders
    game._is_in_debug_mode = borders
    path = game.tilemap.waypoints
    for tower_type, waypoint in ((1, path[1]), (2, path[1]), (3, path[2])):
        row, col = int(waypoint.y // TILE_SIZE) + 1, int(waypoint.x // TILE_SIZE) + 1
        tower = TowerFactory.create(
            tower_type,
            row,
            col,
            game.tower_controller._tower_config,
            game.assets,
            game.audio,
            game.map_width,
        )
        game.towers.append(tower)
    game.game_state.is_started = True
    for tick in range(1500):
        game._tick()
        if tick % 10:
            continue
        game.draw()
        if borders:
            game._draw_debug_overlays()
    return (
        game.game_state.money,
        game.game_state.lives,
        round(game.game_state.time_ms),
        [(e.id, round(e.hp), tuple(map(round, e.position))) for e in game.enemies],
        [(t.tower_type, t.kills, t.damage_dealt, t.hp) for t in game.towers],
        len(game.orphan_shots),
    )


@pytest.mark.slow  # two 1500-tick battles: the first kills only come late
def test_drawing_the_borders_changes_no_game_state(monkeypatch, tmp_path, fake_ticks):
    monkeypatch.setattr(app.game, "SaveStore", partial(SaveStore, directory=tmp_path))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (900, 500))
    with_borders = run_battle(3, borders=True)
    assert with_borders == run_battle(3, borders=False)
    money, lives, time_ms, enemies, towers, orphans = with_borders
    assert enemies and any(
        kills or dealt for _, kills, dealt, _ in towers
    )  # a real fight


# ── the menu demo ───────────────────────────────────────────────────────────


def test_the_menu_demo_battle_gets_no_borders(game, monkeypatch):
    calls = []
    monkeypatch.setattr(app.game, "draw_world_borders", lambda *a, **k: calls.append(1))
    game._show_debug_borders = True
    game.panel_manager.current_panel = "main_menu"
    for _ in range(3):
        frame(game)
    assert calls == []


# ── cost ────────────────────────────────────────────────────────────────────


@pytest.mark.slow  # the heavy benchmark scene: 4 s and more
@pytest.mark.parametrize("keys", ["F2", "F1+F2"])
def test_the_overlays_create_no_fonts_and_the_borders_no_surfaces(
    bench, monkeypatch, keys
):
    """The heavy benchmark scene with the overlays on and the mouse over a
    tower (so its label and range circles are drawn): no font is created. The
    borders add no surface and render no text (their labels are cached); the
    F1 panel renders its text again when the counts change, which they do every
    frame in this scene, so only fonts are checked for it."""
    from test_frame_work import WorkCounter

    warmup = frames = 60  # fewer than test_frame_work's, the budget scales with them

    with (
        bench.saves_redirected(),
        bench.scene("game", (1920, 1080), 12) as (
            game,
            between_frames,
        ),
    ):
        game._show_debug_borders = "F2" in keys
        game._is_in_debug_mode = "F1" in keys
        # The scene never starts a game, so the popups' full-screen overlays
        # still count as HUD under the mouse: look through them.
        monkeypatch.setattr(game.tower_controller, "is_over_ui", lambda pos: False)
        drawn = []
        real = app.game.draw_world_borders
        monkeypatch.setattr(
            app.game,
            "draw_world_borders",
            lambda *a, **k: (drawn.append(1), real(*a, **k)),
        )

        def top_up():  # the heavy scene would end in a game over popup
            game.game_state.lives = 10**6
            between_frames()

        for _ in range(warmup):
            top_up()
            game._frame()
        tower = next(t for t in game.towers if not t.is_flying)
        game.camera.center_on(tower.position)
        spot = screen_of(game, tower.position)
        monkeypatch.setattr(pygame.mouse, "get_pos", lambda: spot)
        for _ in range(warmup):
            top_up()
            game._frame()
        drawn.clear()
        with WorkCounter() as counter:
            for _ in range(frames):
                counter.active(False)
                top_up()
                counter.active(True)
                game._frame()
        assert game.tower_controller.object_at(game.mouse.position) is not None
        assert len(drawn) == (frames if "F2" in keys else 0)
    assert counter.counts["font_created"] == 0
    if keys == "F2":
        assert counter.counts["font_render"] == 0
        assert counter.counts["surface_created"] <= frames * 0.5
