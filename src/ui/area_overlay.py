"""What the area selection draws on the map (#294): the box, a mark on everything in
it, what the action under the pointer would change, and while dragging the label
over the box. Drawing only: what is selected and what it costs are given.

Every mark is a small picture made once for the zoom and drawn only where it is
in view. The box has no tint: that would be a blit as big as the box, which can be
the whole screen.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pygame
from pygamine import ALPHA_BLIT, AssetManager, Camera

from domain.game_state import GROUND_TOWER_TYPES
from gameplay.area import BUY, CLEAR, REPAIR, SELL, UPGRADE, Area, Contents
from gameplay.bulk import Offer
from gameplay.towers.turret_picture import turret_picture
from ui.area_icons import action_icon
from ui.area_menu import PARTIAL, Writer
from ui.area_text import FREE_TILE, OBSTACLE, TOWER, WRECK, content_counts, offer_text
from ui.dark_widgets import DANGER_FILL, MAIN_FILL, OUTLINE, SECONDARY_FILL, WHITE
from util.constants import TILE_SIZE
from util.text import money

if TYPE_CHECKING:
    from gameplay.tilemap import Tilemap

SHADE: Final = (20, 20, 20, 255)  # the dark edge of the yellow lines
FREE_FILL: Final = (255, 255, 255, 95)
FREE_EDGE: Final = (255, 255, 255, 190)
UNCOVERED_FILL: Final = (120, 124, 130, 255)  # what the money doesn't cover
LABEL_FILL: Final = (20, 22, 26)
SUPERSAMPLE: Final = 4

# World px (zoom 1).
FRAME_INSET, FRAME_WIDTH, FRAME_RADIUS = 1, 4, 9
FREE_INSET, FREE_RADIUS = 7, 7
BADGE_SIZE = 28
# Screen px in the authored layout.
BOX_WIDTH, BOX_EDGE = 5, 2
LABEL_TEXT, LABEL_ICON, LABEL_HEIGHT = 25, 28, 48
LABEL_PADDING, LABEL_GAP, LABEL_LIFT = 18, 8, 12

BADGE_FILLS: Final = {
    UPGRADE: MAIN_FILL,
    REPAIR: DANGER_FILL,
    CLEAR: SECONDARY_FILL,
    SELL: DANGER_FILL,
}


@dataclass(frozen=True)
class AreaView:
    """What to show this frame. `action` is what the marks are about (None: just
    what is there): the one under the pointer, or the buying a drag with a picked
    tower does on release; `offer` is that one's. `label`: while dragging."""

    area: Area
    contents: Contents
    action: str | None = None
    offer: Offer | None = None
    label: bool = False


@dataclass
class _Marks:
    """The marks' pictures at one zoom."""

    frame: pygame.Surface
    free: pygame.Surface
    badges: dict[tuple[str, bool], pygame.Surface] = field(default_factory=dict)
    towers: dict[str, pygame.Surface] = field(default_factory=dict)
    # The part of each picture that has anything in it.
    parts: dict[pygame.Surface, pygame.Rect] = field(default_factory=dict)


class AreaOverlay:
    def __init__(self, assets: AssetManager, tilemap: Tilemap, ui_scale: float) -> None:
        self._assets = assets
        self._tilemap = tilemap
        self._marks: _Marks | None = None
        self._scale: float | None = None  # the zoom `_marks` is for
        self.set_ui_scale(ui_scale)

    def set_ui_scale(self, ui_scale: float) -> None:
        self._writer = Writer(self._assets, ui_scale)
        self._label: tuple[object, pygame.Surface] | None = None

    def draw(
        self,
        surface: pygame.Surface,
        camera: Camera,
        view: AreaView,
        game_area: pygame.Rect,
    ) -> None:
        if self._marks is None or camera.scale != self._scale:
            self._marks, self._scale = self._make_marks(camera.scale), camera.scale
        self._draw_marks(surface, camera, view, self._marks, game_area)
        if view.area.whole_map:
            return
        box = self.box_rect(camera, view.area)
        self._draw_box(surface, box)
        if view.label:
            self._draw_label(surface, box, view, game_area)

    # ── the box ───────────────────────────────────────────────────────────────

    @staticmethod
    def box_rect(camera: Camera, area: Area) -> pygame.Rect:
        """The area on the screen."""
        rows, cols = area.rows, area.cols
        start = camera.world_to_screen((cols[0] * TILE_SIZE, rows[0] * TILE_SIZE))
        end = camera.world_to_screen(
            ((cols[-1] + 1) * TILE_SIZE, (rows[-1] + 1) * TILE_SIZE)
        )
        left, top = round(start.x), round(start.y)
        return pygame.Rect(left, top, round(end.x) - left, round(end.y) - top)

    def _draw_box(self, surface: pygame.Surface, box: pygame.Rect) -> None:
        """A yellow line with a thin dark edge on both sides: yellow alone vanishes
        on sand."""
        width, edge = self._writer.px(BOX_WIDTH), self._writer.px(BOX_EDGE)
        box = box.inflate(2 * width, 2 * width)  # around the tiles, not on them
        shade = box.inflate(2 * edge, 2 * edge)
        pygame.draw.rect(surface, SHADE, shade, width + 2 * edge)
        pygame.draw.rect(surface, OUTLINE, box, width)

    # ── the marks ─────────────────────────────────────────────────────────────

    def _draw_marks(self, surface, camera, view: AreaView, marks, game_area) -> None:
        size = TILE_SIZE * camera.scale
        origin = camera.world_to_screen((0, 0))
        # The marks' own overhang (badges) is less than half a tile.
        seen = game_area.inflate(2 * size, 2 * size)
        blits: list[tuple] = []

        def stamp(image: pygame.Surface, tiles: Iterable[tuple[int, int]]) -> None:
            # Only the picture's own part of the tile: the free square's empty
            # margin alone is a third of all the pixels.
            part = parts.get(image)
            if part is None:
                part = parts[image] = image.get_bounding_rect()
            # A mark is as large as the tile; a turret's picture is centered on it.
            left = origin.x + part.x + (marks.free.get_width() - image.get_width()) / 2
            top = origin.y + part.y + (marks.free.get_height() - image.get_height()) / 2
            for row, col in tiles:
                place = (round(left + col * size), round(top + row * size))
                if seen.collidepoint(place):
                    blits.append((image, place, part, ALPHA_BLIT))

        contents, action, parts = view.contents, view.action, marks.parts
        stamp(marks.free, contents.free)
        if action is not None and view.offer is not None and action in BUY.values():
            # Each turret where it will stand once built (its barrel to the right).
            stamp(self._tower(marks, action), view.offer.covered)
        else:
            stamp(marks.frame, self._tiles((*contents.towers, *contents.wrecks)))
            stamp(marks.frame, self._tiles(contents.obstacles))
            for kind, targets, covered in _badges(view):
                badge = self._badge(marks, kind, covered)
                stamp(badge, self._tiles(targets, corner=True))
        surface.blits(blits, doreturn=False)

    def _tiles(self, things: Iterable, corner: bool = False) -> list[tuple[int, int]]:
        """The tiles of towers or obstacles; with `corner` only an obstacle's top
        right one, for its badge."""
        tiles = []
        for thing in things:
            if hasattr(thing, "bounds"):
                rows, cols = self._tilemap.cells(thing)
                if corner:
                    rows, cols = rows[:1], cols[-1:]
                tiles += [(row, col) for row in rows for col in cols]
            else:
                tiles.append((thing.row, thing.col))
        return tiles

    # ── the pictures ──────────────────────────────────────────────────────────

    @staticmethod
    def _make_marks(scale: float) -> _Marks:
        size = max(1, round(TILE_SIZE * scale))

        def px(value: float) -> int:
            return max(1, round(value * scale))

        frame = pygame.Surface((size, size), pygame.SRCALPHA)
        rect = frame.get_rect().inflate(-2 * px(FRAME_INSET), -2 * px(FRAME_INSET))
        width, radius = px(FRAME_WIDTH), px(FRAME_RADIUS)
        pygame.draw.rect(frame, SHADE, rect, width + 2 * px(1), border_radius=radius)
        line = rect.inflate(-2 * px(1), -2 * px(1))
        pygame.draw.rect(frame, OUTLINE, line, width, border_radius=radius)

        free = pygame.Surface((size, size), pygame.SRCALPHA)
        rect = free.get_rect().inflate(-2 * px(FREE_INSET), -2 * px(FREE_INSET))
        radius = px(FREE_RADIUS)
        pygame.draw.rect(free, FREE_FILL, rect, border_radius=radius)
        pygame.draw.rect(free, FREE_EDGE, rect, px(2), border_radius=radius)
        return _Marks(frame, free)

    def _tower(self, marks: _Marks, action: str) -> pygame.Surface:
        """The tower `action` buys, at the zoom."""
        image = marks.towers.get(action)
        if image is None:
            sprite = turret_picture(self._assets, _tower_type(action), 1)
            image = pygame.transform.smoothscale_by(
                sprite, marks.free.get_width() / TILE_SIZE
            )
            marks.towers[action] = image
        return image

    def _badge(self, marks: _Marks, action: str, covered: bool) -> pygame.Surface:
        """A tile-sized picture with a round badge in its top right corner."""
        image = marks.badges.get((action, covered))
        if image is None:
            size = marks.frame.get_width()
            fill = BADGE_FILLS[action] if covered else UNCOVERED_FILL
            across = max(8, round(BADGE_SIZE * size / TILE_SIZE))
            badge = _round_badge(self._assets, action, fill, across)
            image = pygame.Surface((size, size), pygame.SRCALPHA)
            image.blit(badge, badge.get_rect(topright=(size, 0)))
            marks.badges[(action, covered)] = image
        return image

    # ── the label ─────────────────────────────────────────────────────────────

    def _draw_label(
        self,
        surface: pygame.Surface,
        box: pygame.Rect,
        view: AreaView,
        game_area: pygame.Rect,
    ) -> None:
        """Over the box, or inside the screen's edge where there is no room."""
        parts = _label_parts(view)
        if not parts:
            return
        key = (tuple(parts), view.action)
        if self._label is None or self._label[0] != key:
            self._label = (key, self._make_label(parts, view.action))
        image = self._label[1]
        place = image.get_rect(
            midbottom=(box.centerx, box.top - self._writer.px(LABEL_LIFT))
        )
        place.clamp_ip(game_area)
        surface.blit(image, place, special_flags=ALPHA_BLIT)

    def _make_label(
        self, parts: list[tuple[str, str, tuple[int, int, int]]], action: str | None
    ) -> pygame.Surface:
        px = self._writer.px
        pieces: list[tuple[pygame.Surface, int]] = []  # with the gap after each
        for icon, text, color in parts:
            pieces.append((self._label_icon(icon, action), px(LABEL_GAP)))
            words = self._writer.render(text, LABEL_TEXT, color, 10_000, bold=True)
            pieces.append((words, px(LABEL_PADDING)))
        width = px(LABEL_PADDING) + sum(i.get_width() + gap for i, gap in pieces)
        label = pygame.Surface((width, px(LABEL_HEIGHT)), pygame.SRCALPHA)
        pygame.draw.rect(label, LABEL_FILL, label.get_rect(), border_radius=px(10))
        x = px(LABEL_PADDING)
        for image, gap in pieces:
            label.blit(image, image.get_rect(midleft=(x, label.get_height() // 2)))
            x += image.get_width() + gap
        return label

    def _label_icon(self, icon: str, action: str | None) -> pygame.Surface:
        size = self._writer.px(LABEL_ICON)
        if icon in (WRECK, OBSTACLE):
            return action_icon(self._assets, REPAIR if icon == WRECK else CLEAR, size)
        if icon == FREE_TILE:
            image = pygame.Surface((size, size), pygame.SRCALPHA)
            line = max(1, size // 12)
            pygame.draw.rect(image, WHITE, image.get_rect(), line, size // 6)
            arm = size // 4
            bar = pygame.Rect(0, 0, 2 * arm, line)
            for rect in (bar, pygame.Rect(0, 0, line, 2 * arm)):
                rect.center = image.get_rect().center
                pygame.draw.rect(image, WHITE, rect)
            return image
        if icon == COIN:
            sheet = self._assets.get_image("coin_sheet")
            side = sheet.get_height()
            return pygame.transform.scale(
                sheet.subsurface((0, 0, side, side)), (size, size)
            )
        tower = action if action in BUY.values() else BUY[2]
        assert tower is not None
        return pygame.transform.smoothscale(
            self._assets.get_image(f"buy_tower_{tower.removeprefix('buy_')}"),
            (size, size),
        )


COIN: Final = "coin"


def _tower_type(action: str) -> int:
    """The type of the tower `action` buys."""
    return next(t for t in GROUND_TOWER_TYPES if BUY[t] == action)


def _badges(view: AreaView) -> list[tuple[str, tuple, bool]]:
    """(action, what it marks, whether the money covers those): the wrecks and the
    obstacles, or only what the action under the pointer would change."""
    if view.offer is None or view.action is None:
        return [
            (REPAIR, view.contents.wrecks, True),
            (CLEAR, view.contents.obstacles, True),
        ]
    offer = view.offer
    return [
        (view.action, offer.covered, True),
        (view.action, offer.targets[offer.count :], False),
    ]


def _label_parts(view: AreaView) -> list[tuple[str, str, tuple[int, int, int]]]:
    """(icon, text, color) for each part of the label."""
    if view.action is None:
        return [(noun, text, WHITE) for noun, text in content_counts(view.contents)]
    offer = view.offer
    if offer is None or not offer.targets:
        return []
    color = PARTIAL if offer.is_partial else WHITE
    count = offer_text(view.action, offer)
    return [(TOWER, count, color), (COIN, money(offer.price), WHITE)]


def _round_badge(
    assets: AssetManager, action: str, fill: tuple[int, ...], across: int
) -> pygame.Surface:
    big = across * SUPERSAMPLE
    badge = pygame.Surface((big, big), pygame.SRCALPHA)
    middle = (big // 2, big // 2)
    pygame.draw.circle(badge, SHADE, middle, big // 2)
    pygame.draw.circle(badge, fill, middle, big // 2 - SUPERSAMPLE)
    icon = action_icon(assets, action, round(big * 0.62))
    badge.blit(icon, icon.get_rect(center=middle))
    return pygame.transform.smoothscale(badge, (across, across))
