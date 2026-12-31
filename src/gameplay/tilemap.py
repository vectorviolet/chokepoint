"""Tower-defense Tiled map for Chokepoint.

Extends `pygamine.assets.tiledmap.TiledMap` with the TD-specific parsing this game
needs on top of the generic loader: the enemy path, the spawn marker, and the
buildable grid. Generic concerns (tile dimensions, object iteration, the
offscreen pre-render, and the camera-aware draw) live in the base class.

TMX conventions this loader expects:

- `infinite="0"` in the map header. pytmx 3.32 does not load infinite maps;
  run `python scripts/convert_tmx_to_finite.py <map.tmx>` once after exporting
  from Tiled in infinite mode.
- An object group named `Markers` containing point objects named `"spawn"`
  and `"end"`.
- An object group named `Paths` containing polyline objects, one per path.
- A tile layer named `Road` whose tiles describe the enemy path geometry.
- Buildable tiles are outside the road, obstacles, and existing towers.
- An object group named `Obstacles` containing unrotated tile objects or
  rectangles (rotation, polygons, polylines, ellipses and points fail an
  assert; zero-area objects are ignored). Their bounds block construction, even
  when they have no image. A hidden group, or a hidden object, is ignored: it
  neither draws nor blocks.

An obstacle whose picture has a kind in config/obstacles.yaml can be cleared for
money (`clear()`), which frees its tiles until `restore_obstacles()`. Its identity,
also in the saves (ADR 0014), is the object's Tiled id.
"""

from __future__ import annotations

import copy
import logging
from dataclasses import dataclass
from math import ceil, floor
from pathlib import Path
from typing import override
from xml.etree import ElementTree

import pygame
from pygame.math import Vector2
import pytmx

from pygamine import TiledMap

from domain.game_state import ObstacleKind
from util.config_loader import load_obstacle_kinds

logger = logging.getLogger(__name__)


_WAY_LAYER = "Road"
_MARKERS_GROUP = "Markers"
_PATHS_GROUP = "Paths"
_OBSTACLES_GROUP = "Obstacles"
_UNSUPPORTED_SHAPE_TAGS = ("polygon", "polyline", "ellipse", "point")
_FLIP_BITS = 0xF0000000  # the flip flags Tiled keeps in a gid's top bits


@dataclass(frozen=True)
class Obstacle:
    """A static map obstacle: its art (None for a bare rectangle), its bounds, its
    Tiled object id and what it is (None: it can't be cleared)."""

    image: pygame.Surface | None
    bounds: pygame.FRect
    id: int
    kind: ObstacleKind | None = None


class Tilemap(TiledMap):
    """A Tiled .tmx plus Chokepoint's tower-defense parsing."""

    def __init__(self, tmx_path: str | Path) -> None:
        super().__init__(tmx_path)
        self.waypoints: list[Vector2] = self._load_first_path()
        self._spawn_col, self._spawn_row = self._load_marker("spawn")
        self._unsupported_shape_ids = self._find_unsupported_shape_ids(tmx_path)
        self._kinds_by_id = self._find_kinds(tmx_path)
        self._all_obstacles = self._load_obstacles()
        # The obstacles still standing: what is drawn and what blocks.
        self.obstacles: list[Obstacle] = list(self._all_obstacles)
        self.buildable_grid: list[list[bool]] = self._compute_buildable()
        # The map with every obstacle, baked once and shared with copies.
        self._uncleared_surfaces: dict[bool, pygame.Surface] = {}

    # ── loaders ───────────────────────────────────────────────────────────

    def _load_first_path(self) -> list[Vector2]:
        for obj in self.iter_objects(_PATHS_GROUP):
            points: list | None = getattr(obj, "points", None)
            if points:
                return [Vector2(p.x, p.y) for p in points]
        return []

    def _load_marker(self, name: str) -> tuple[int | None, int | None]:
        for obj in self.iter_objects(_MARKERS_GROUP):
            if (obj.name or "").lower() == name.lower():
                col = int(obj.x // self.tile_size)
                row = int(obj.y // self.tile_size)
                return col, row
        return None, None

    def _load_obstacles(self) -> list[Obstacle]:
        obstacles = []
        # Hidden groups and objects are skipped, like hidden tile layers.
        for layer in self.tmx.visible_layers:
            if not (
                isinstance(layer, pytmx.TiledObjectGroup)
                and layer.name == _OBSTACLES_GROUP
            ):
                continue
            for obj in layer:
                if not obj.visible:
                    continue
                assert obj.rotation == 0, (
                    f"Obstacle object {obj.id} is rotated; only unrotated "
                    "tile objects and rectangles are supported"
                )
                assert obj.id not in self._unsupported_shape_ids, (
                    f"Obstacle object {obj.id} is a polygon, polyline, ellipse "
                    "or point; only tile objects and rectangles are supported"
                )
                if obj.width <= 0 or obj.height <= 0:
                    continue  # zero-area objects neither draw nor block
                # pytmx already converts tile-object y from bottom to top.
                bounds = pygame.FRect(obj.x, obj.y, obj.width, obj.height)
                obstacles.append(
                    Obstacle(
                        self._obstacle_image(obj, bounds),
                        bounds,
                        obj.id,
                        self._kinds_by_id.get(obj.id),
                    )
                )

        return obstacles

    @staticmethod
    def _find_kinds(tmx_path: str | Path) -> dict[int, ObstacleKind]:
        """Obstacle object id -> its kind, from the tileset gid in the .tmx
        (pytmx renumbers gids, so it can't tell)."""
        kinds = load_obstacle_kinds()
        root = ElementTree.parse(tmx_path).getroot()
        found = {}
        for group in root.iter("objectgroup"):
            if group.get("name") != _OBSTACLES_GROUP:
                continue
            for obj in group.iter("object"):
                kind = kinds.get(int(obj.get("gid", 0)) & ~_FLIP_BITS)
                if kind is not None:
                    found[int(obj.get("id", 0))] = kind
        return found

    @staticmethod
    def _obstacle_image(
        obj: pytmx.TiledObject, bounds: pygame.FRect
    ) -> pygame.Surface | None:
        """The object's image sized to the whole cells blocking covers."""
        image = obj.image
        if image is None:
            return None
        size = (
            ceil(bounds.right) - floor(bounds.left),
            ceil(bounds.bottom) - floor(bounds.top),
        )
        if image.get_size() != size:
            image = pygame.transform.scale(image, size)
        return image

    @staticmethod
    def _find_unsupported_shape_ids(tmx_path: str | Path) -> set[int]:
        """Ids of Obstacles objects pytmx can't tell from rectangles.

        pytmx drops the `<ellipse/>` and `<point/>` children and gives polygons
        a bounding box, so they would otherwise load as plain rectangles.
        """
        root = ElementTree.parse(tmx_path).getroot()
        return {
            int(obj.get("id", 0))
            for group in root.iter("objectgroup")
            if group.get("name") == _OBSTACLES_GROUP
            for obj in group.iter("object")
            if any(obj.find(tag) is not None for tag in _UNSUPPORTED_SHAPE_TAGS)
        }

    def _compute_buildable(self) -> list[list[bool]]:
        grid = [[True for _ in range(self.cols)] for _ in range(self.rows)]
        for layer in self.tmx.layers:
            if not (
                isinstance(layer, pytmx.TiledTileLayer) and layer.name == _WAY_LAYER
            ):
                continue
            for x, y, gid in layer.iter_data():
                if gid != 0 and 0 <= y < self.rows and 0 <= x < self.cols:
                    grid[y][x] = False

        for obs in self.obstacles:
            rows, cols = self.cells(obs)
            for row in rows:
                for col in cols:
                    grid[row][col] = False

        return grid

    @override
    def pre_render(self, alpha: bool = False) -> pygame.Surface:
        """Bake static obstacle images into the map before the base class caches it."""
        uncleared = len(self.obstacles) == len(self._all_obstacles)
        if uncleared and alpha in self._uncleared_surfaces:
            return self._uncleared_surfaces[alpha]
        surface = super().pre_render(alpha=alpha)
        for obs in self.obstacles:
            if obs.image is not None:
                surface.blit(obs.image, (floor(obs.bounds.left), floor(obs.bounds.top)))
        if uncleared:
            self._uncleared_surfaces[alpha] = surface
        return surface

    # ── clearing ──────────────────────────────────────────────────────────

    def cells(self, obstacle: Obstacle) -> tuple[range, range]:
        """The (rows, cols) of the tiles `obstacle` blocks: every one its bounds
        intersect, clipped to the map."""
        bounds, size = obstacle.bounds, self.tile_size
        rows = range(
            max(0, floor(bounds.top / size)), min(self.rows, ceil(bounds.bottom / size))
        )
        cols = range(
            max(0, floor(bounds.left / size)), min(self.cols, ceil(bounds.right / size))
        )
        return rows, cols

    def clearable_at(self, row: int, col: int) -> Obstacle | None:
        """The standing obstacle with a kind that covers tile (row, col), the one
        drawn on top if several do; None."""
        for obstacle in reversed(self.obstacles):
            rows, cols = self.cells(obstacle)
            if obstacle.kind is not None and row in rows and col in cols:
                return obstacle
        return None

    def clear(self, *obstacles: Obstacle) -> None:
        """Removes `obstacles` from the map: their tiles are free unless something
        else blocks them, and the next draw bakes the map without them."""
        ids = {obstacle.id for obstacle in obstacles}
        self._set_standing([o for o in self.obstacles if o.id not in ids])

    def restore_obstacles(self) -> None:
        """Every obstacle back, as a new run has them."""
        if len(self.obstacles) != len(self._all_obstacles):
            self._set_standing(list(self._all_obstacles))

    def _set_standing(self, obstacles: list[Obstacle]) -> None:
        self.obstacles = obstacles
        self.buildable_grid = self._compute_buildable()
        self._native_surface = None  # baked again, once, by the next draw()
        self._scaled_surface = None

    def pristine_copy(self) -> Tilemap:
        """This map with every obstacle and a cleared state of its own, for the
        menu demo. The baked map is shared while nothing is cleared."""
        other = copy.copy(self)
        other._set_standing(list(self._all_obstacles))
        return other

    def cleared_to_save(self) -> list[int]:
        """The ids of the cleared obstacles, sorted."""
        standing = {obstacle.id for obstacle in self.obstacles}
        return sorted(o.id for o in self._all_obstacles if o.id not in standing)

    def restore_cleared(self, saved: object) -> None:
        """Clears what a save's `cleared_to_save()` names, on top of every
        obstacle back (`saved` None: a save without any). An entry that names no
        clearable obstacle of this map is skipped with a warning."""
        self.restore_obstacles()
        if saved is None:
            return
        if not isinstance(saved, list):
            logger.warning("Ignored the save's cleared obstacles: not a list")
            return
        clearable = {o.id: o for o in self._all_obstacles if o.kind is not None}
        found = []
        for entry in saved:
            # type(), not isinstance(): True would count as the id 1
            if type(entry) is int and entry in clearable:
                found.append(clearable[entry])
            else:
                logger.warning("Skipped a saved cleared obstacle: %r", entry)
        if found:
            self.clear(*found)

    # ── public API ────────────────────────────────────────────────────────

    @property
    def routes(self) -> list[list[Vector2]]:
        """The polylines the enemies walk (one until the map has several, #17)."""
        return [self.waypoints]

    @property
    def flight_lines(self) -> list[list[Vector2]]:
        """The lines the enemy planes fly: one, straight from the road's entrance to
        its exit. Planes take the first (gameplay.combat.wave_manager)."""
        return [[self.waypoints[0], self.waypoints[-1]]]

    def route_for(self, *, flying: bool) -> list[Vector2]:
        """The points an enemy goes through: the road's, or a plane's line."""
        return self.flight_lines[0] if flying else self.waypoints

    def get_spawn_tile(self) -> list[int | None]:
        return [self._spawn_col, self._spawn_row]
