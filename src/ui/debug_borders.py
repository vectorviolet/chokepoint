"""F2 borders for the battle's world sprites, and F1's object counts.

pygamine outlines the UI objects of the current panel by itself; the battle's
sprites are drawn through the camera, so the game outlines them here. Each
number comes from the code the game runs: sprite boxes are worked out the way
`Camera.draw()` blits (test_debug_borders.py compares them with the drawn
pixels), areas use the shots' own constants and the click areas the placement
controller's own functions.

Colors (the legend is in docs/devlog/2026-12-07-debug-borders.md):

    green    the sprite as drawn (a box per drawn surface: a turret and its
             platform, a tank's hull and turret, a plane and its shadow)
    red      the area a shot uses: a missile's or shell's explosion distance,
             a bomb's splash radius, around the shot's position
    cyan     the click area: an enemy's or a plane's sprite rect grown by
             ENEMY_CLICK_PADDING, a ground tower's tile. A tile is as big as
             the tower's platform box, so there the shared outline alternates
             cyan and green dashes (both stay visible, on the real edge)
    white    the `position` that distances are measured to, a small cross
    magenta  the range of the tower under the mouse and of the selected one
             (a plane's is its bombs' splash radius), the heavy cannon's blind
             spot as the inner circle
    yellow   the object under the mouse (the one a click picks) and its label
"""

from __future__ import annotations

import pygame

from gameplay.battle import BattleSimulation
from gameplay.combat.enemy import Enemy
from gameplay.combat.enemy_plane import EnemyPlane
from gameplay.combat.projectile import Bomb, Projectile
from gameplay.combat.tank import Tank, TankBullet
from gameplay.combat.shots import is_over_map
from gameplay.combat.tower_placement import click_rect, tile_rect
from gameplay.tilemap import Obstacle
from gameplay.towers import BaseTower, GroundTower, PlaneTower
from pygamine import Camera, Debug

SPRITE_COLOR = Debug.GIZMO_COLOR
AREA_COLOR = (255, 70, 50)
CLICK_COLOR = (0, 200, 255)
POSITION_COLOR = (255, 255, 255)
RANGE_COLOR = (255, 0, 255)
HOVER_COLOR = Debug.HOVER_COLOR

SHARED_EDGE_TOLERANCE = 1  # px: boxes this close count as the same
DASH_LENGTH = 4  # px of a dash, and of the gap after it
POSITION_ARM = 4  # screen px from the center of a position cross to its tips


def scaled_size(camera: Camera, size: tuple[int, int]) -> tuple[int, int]:
    """`size` of an image after `Camera.scale_image()` (whole pixels, cut)."""
    if abs(camera.scale - 1.0) < 1e-6:
        return size
    return int(size[0] * camera.scale), int(size[1] * camera.scale)


def sprite_box(camera: Camera, image: pygame.Surface, world_center) -> pygame.Rect:
    """The screen rect `Camera.draw()` blits `image` into when its entity's
    rect is centered on `world_center`: the image scaled by the camera's zoom,
    centered on the point."""
    center = camera.world_to_screen(world_center)
    box = pygame.Rect((0, 0), scaled_size(camera, image.get_size()))
    box.center = (int(center.x), int(center.y))
    return box


def world_to_screen_rect(camera: Camera, world: pygame.Rect) -> pygame.Rect:
    """A world rect (a click area) on screen."""
    top_left = camera.world_to_screen(world.topleft)
    return pygame.Rect(
        round(top_left.x),
        round(top_left.y),
        round(camera.scaled(world.width)),
        round(camera.scaled(world.height)),
    )


def entity_box(camera: Camera, entity) -> pygame.Rect:
    """The box of a sprite object that the camera draws (a tower, an enemy, a shot)."""
    image = entity.image
    assert image is not None, f"{entity!r} has no sprite to draw"
    return sprite_box(camera, image, entity.rect.center)


def drawn_boxes(camera: Camera, entity) -> list[pygame.Rect]:
    """The boxes of every sprite drawn for `entity`, its own first. A wreck
    has no turret: its platform is all of it."""
    extra = extra_boxes(camera, entity)
    if isinstance(entity, BaseTower) and entity.is_destroyed():
        return extra
    return [entity_box(camera, entity), *extra]


def extra_boxes(camera: Camera, entity) -> list[pygame.Rect]:
    """The other sprites drawn with `entity`'s own, under it (a ground
    tower's platform, a plane's shadow) or over it (a tank's turret)."""
    if isinstance(entity, GroundTower):
        return [entity_box(camera, entity.platform)]
    if isinstance(entity, PlaneTower):
        size = scaled_size(camera, entity.shadow_image().get_size())
        return [pygame.Rect(entity.shadow_screen_pos(camera), size)]
    if isinstance(entity, Tank):
        box = pygame.Rect((0, 0), scaled_size(camera, entity.muzzle_image.get_size()))
        box.center = entity.muzzle_screen_center(camera)
        return [box]
    if isinstance(entity, EnemyPlane):
        size = scaled_size(camera, entity.shadow_image.get_size())
        box = pygame.Rect((0, 0), size)
        box.center = entity.shadow_screen_center(camera)
        return [box]
    return []


def shot_radius(shot) -> float | None:
    """The distance (world px) the game measures a shot's effect with, from
    the shot's position: a missile's or shell's explosion distance, a bomb's
    splash radius. None for a muzzle flash, which hits at once and has no area."""
    if isinstance(shot, (Projectile, TankBullet)):
        return type(shot).EXPLODE_DISTANCE
    if isinstance(shot, Bomb):
        return shot.radius
    return None


def click_area(entity) -> pygame.Rect | None:
    """The world rect a click picks `entity` in, or None for what has none: an
    enemy and a plane by their sprite rect grown by ENEMY_CLICK_PADDING, a
    ground tower by its tile."""
    if isinstance(entity, PlaneTower):
        return click_rect(entity.sprite_rect())
    if isinstance(entity, BaseTower):
        return tile_rect(entity.row, entity.col)
    if isinstance(entity, Enemy):
        return click_rect(entity.rect)
    return None


def label_for(entity) -> str:
    """The kind, level and HP shown for the object under the mouse."""
    if isinstance(entity, PlaneTower):
        return f"Plane lvl {entity.level}"
    if isinstance(entity, BaseTower):
        kind = "Wreck" if entity.is_destroyed() else "Tower"
        return f"{kind} {entity.tower_type} lvl {entity.level} HP {entity.hp}/{entity.max_hp}"
    if isinstance(entity, EnemyPlane):
        return f"Enemy plane HP {entity.hp}/{entity.max_hp}"
    kind = "Tank" if isinstance(entity, Tank) else "Enemy"
    return f"{kind} {entity.enemy_type} HP {entity.hp}/{entity.max_hp}"


def draw_world_borders(
    surface: pygame.Surface,
    camera: Camera,
    battle: BattleSimulation,
    game_area: pygame.Rect,
    hovered: BaseTower | Enemy | Obstacle | None,
    selected: BaseTower | None,
) -> None:
    """Outlines everything `battle._draw_battle()` draws, clipped to
    `game_area`. `hovered` is what a click at the mouse would pick, `selected`
    the selected tower; only those two get range circles, and only `hovered`
    a label (circles for every tower at once are unreadable)."""
    old_clip = surface.get_clip()
    surface.set_clip(game_area)
    try:
        _draw_click_areas(surface, camera, battle)
        _draw_sprite_boxes(surface, camera, battle)
        _mark_shared_edges(surface, camera, battle)
        _draw_shot_areas(surface, camera, battle)
        _draw_positions(surface, camera, battle)
        shown = [t for t in (hovered, selected) if isinstance(t, BaseTower)]
        for tower in dict.fromkeys(shown):  # once if it is both
            _draw_range(surface, camera, tower)
        if hovered is not None:
            _draw_hovered(surface, camera, hovered)
    finally:
        surface.set_clip(old_clip)


def _shown_enemies(battle) -> list[Enemy]:
    """Without the planes outside the map, which aren't drawn either."""
    return [enemy for enemy in battle.enemies if is_over_map(enemy, battle)]


def _draw_click_areas(surface, camera, battle) -> None:
    for entity in (*battle.towers, *_shown_enemies(battle)):
        area = click_area(entity)
        assert area is not None  # a tower or an enemy
        Debug.draw_rect(surface, world_to_screen_rect(camera, area), CLICK_COLOR)


def _draw_sprite_boxes(surface, camera, battle) -> None:
    for entity in (*battle.towers, *_shown_enemies(battle), *battle.shots()):
        for box in drawn_boxes(camera, entity):
            Debug.draw_rect(surface, box, SPRITE_COLOR)


def _same_rect(a: pygame.Rect, b: pygame.Rect) -> bool:
    return all(abs(x - y) <= SHARED_EDGE_TOLERANCE for x, y in zip(a, b))


def _mark_shared_edges(surface, camera, battle) -> None:
    """A ground tower's tile is as big as its platform's box (and, with the
    barrel pointing straight, its turret's), so the green box would cover the
    cyan one. Where they coincide, the click area's edge is drawn again as
    dashes of the click color, so the edge shows both colors."""
    for entity in battle.towers:
        area = click_area(entity)
        assert area is not None
        click = world_to_screen_rect(camera, area)
        boxes = drawn_boxes(camera, entity)
        if any(_same_rect(click, box) for box in boxes):
            _draw_dashed_rect(surface, click, CLICK_COLOR)


def _draw_dashed_rect(surface, rect: pygame.Rect, color) -> None:
    """The outline of `rect` (the pixels Debug.draw_rect() paints) in dashes."""
    left, top = rect.left, rect.top
    right, bottom = rect.right - 1, rect.bottom - 1
    step = 2 * DASH_LENGTH
    for start in range(0, rect.width, step):
        end = min(start + DASH_LENGTH, rect.width) - 1
        pygame.draw.line(surface, color, (left + start, top), (left + end, top))
        pygame.draw.line(surface, color, (left + start, bottom), (left + end, bottom))
    for start in range(0, rect.height, step):
        end = min(start + DASH_LENGTH, rect.height) - 1
        pygame.draw.line(surface, color, (left, top + start), (left, top + end))
        pygame.draw.line(surface, color, (right, top + start), (right, top + end))


def _draw_shot_areas(surface, camera, battle) -> None:
    for shot in battle.shots():
        radius = shot_radius(shot)
        if radius is not None:
            Debug.draw_circle(
                surface,
                camera.world_to_screen(shot.position),
                camera.scaled(radius),
                AREA_COLOR,
            )


def _draw_positions(surface, camera, battle) -> None:
    arm = POSITION_ARM
    for entity in (*battle.towers, *_shown_enemies(battle)):
        x, y = camera.world_to_screen(entity.position)
        pygame.draw.line(surface, POSITION_COLOR, (x - arm, y), (x + arm, y))
        pygame.draw.line(surface, POSITION_COLOR, (x, y - arm), (x, y + arm))


def _draw_range(surface, camera, tower: BaseTower) -> None:
    if tower.is_destroyed():
        return  # a wreck shoots at nothing
    center = camera.world_to_screen(tower.position)
    name = "splash" if isinstance(tower, PlaneTower) else "range"
    Debug.draw_circle(
        surface,
        center,
        camera.scaled(tower.range),
        RANGE_COLOR,
        f"{name} {tower.range}",
    )
    if tower.min_range > 0:
        Debug.draw_circle(
            surface,
            center,
            camera.scaled(tower.min_range),
            RANGE_COLOR,
            f"blind spot {tower.min_range}",
        )


def _draw_hovered(surface, camera, entity) -> None:
    if isinstance(entity, Obstacle):
        assert entity.kind is not None  # only a clearable one is under the mouse
        box = world_to_screen_rect(camera, pygame.Rect(entity.bounds))
        label = f"{entity.kind.name.title()} {entity.id}"
        Debug.draw_rect(surface, box, HOVER_COLOR, label, width=2)
        return
    box = drawn_boxes(camera, entity)[0]
    Debug.draw_rect(surface, box, HOVER_COLOR, label_for(entity), width=2)


def count_lines(battle: BattleSimulation) -> list[str]:
    """F1's lines: enemies, towers (ground and planes apart) and shots in
    flight (orphans included, muzzle flashes not)."""
    planes = sum(1 for tower in battle.towers if tower.is_flying)
    shots = sum(1 for shot in battle.shots() if getattr(shot, "outlives_source", False))
    return [
        f"Enemies: {len(battle.enemies)}",
        f"Towers: {len(battle.towers) - planes} ground, {planes} planes",
        f"Shots in flight: {shots}",
    ]
