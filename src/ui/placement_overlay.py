"""What placement mode draws: the grid of free and blocked tiles, the tower
preview under the cursor with its range ring, and the key badges on the buy bar.

Drawing only. What a tile allows, which tower is being placed and what it costs
are the `TowerPlacementController`'s, asked for every frame (the game replaces
the controller's `tower_positions` set each tick, so the overlay never keeps a
copy of it)."""

from typing import TYPE_CHECKING

import pygame
from pygamine import ALPHA_BLIT, AssetManager, Camera, PanelManager
from app.key_bindings import TOWER_ACTIONS, KeyBindings
from app.key_names import key_label
from domain.game_state import PLANE_TYPE, GameState, TowerConfig
from ui.keycaps import fit_text
from ui.range_ring import draw_range_ring
from util.constants import HALF_TILE, TILE_SIZE

if TYPE_CHECKING:
    from gameplay.combat.tower_placement import TowerPlacementController

# The number badges on the buy bar (they name the player's keys, 1-4 by default), at
# the authored layout's size (ui_scale 1); they are HUD, so they follow the UI scale
# (`PlacementOverlay.set_ui_scale`). A long key name widens its badge up to
# the buy button's width, then shrinks, then is cut.
SHORTCUT_RADIUS = 18
SHORTCUT_OFFSET = (-8, -8)
SHORTCUT_BORDER = 2
SHORTCUT_FONT_SIZE = 20
SHORTCUT_MIN_FONT_SIZE = 11
SHORTCUT_BG_COLOR = (30, 30, 30)
SHORTCUT_BORDER_COLOR = (255, 255, 255)
SHORTCUT_TEXT_COLOR = (255, 255, 255)

# Multiplied into the tower preview while the hovered tile can't be built on.
BLOCKED_TINT = (255, 70, 70)
# Index of the upgraded plane's picture in `_tower_images` (after the four types' level-1 ones).
UPGRADED_PLANE_IMAGE = 4


def shortcut_overhang(ui_scale: float) -> int:
    """How far the badges stick out above the buy buttons at `ui_scale`."""
    return round(-SHORTCUT_OFFSET[1] * ui_scale)


def _tinted(image: pygame.Surface, tint: tuple[int, int, int]) -> pygame.Surface:
    """A copy of `image` with its colors multiplied by `tint` (alpha kept)."""
    tinted = image.copy()
    tinted.fill(tint, special_flags=pygame.BLEND_RGB_MULT)
    return tinted


class PlacementOverlay:
    def __init__(
        self,
        controller: "TowerPlacementController",
        assets: AssetManager,
        camera: Camera,
        game_area: pygame.Rect,
        panel_manager: PanelManager,
        key_bindings: KeyBindings,
        tower_config: TowerConfig,
        game_state: GameState,
        ui_scale: float = 1.0,
    ) -> None:
        """`game_area` and `panel_manager` are shared with the game by reference
        (it changes them in place). ui_scale: the size of the HUD's 1-4 badges
        (see `set_ui_scale`)."""
        self._controller = controller
        self._assets = assets
        self._camera = camera
        self._game_area = game_area
        self._panel_manager = panel_manager
        self._key_bindings = key_bindings
        self._tower_config = tower_config
        self._game_state = game_state

        self._block = assets.get_image("tile_block")
        self._enable = assets.get_image("tile_enable")
        self._tower_images = [
            assets.get_image("tower_1_lvl1"),
            assets.get_image("tower_2_lvl1"),
            assets.get_image("tower_3_lvl1"),
            assets.get_image("tower_4_lvl1"),
            assets.get_image("tower_4_lvl2"),
        ]
        self._blocked_tower_images = [
            _tinted(image, BLOCKED_TINT) for image in self._tower_images
        ]
        self.set_ui_scale(ui_scale)

    def set_ui_scale(self, ui_scale: float) -> None:
        """Sizes the 1-4 badges on the buy bar for `ui_scale` (the HUD's scale,
        `Game.ui_scale`). The digits are rendered here, not every frame."""
        assert ui_scale > 0, ui_scale
        self._shortcut_radius = max(1, round(SHORTCUT_RADIUS * ui_scale))
        self._shortcut_border = max(1, round(SHORTCUT_BORDER * ui_scale))
        self._shortcut_offset = (
            round(SHORTCUT_OFFSET[0] * ui_scale),
            -shortcut_overhang(ui_scale),
        )
        self._shortcut_font_size = max(1, round(SHORTCUT_FONT_SIZE * ui_scale))
        self._shortcut_min_font_size = max(1, round(SHORTCUT_MIN_FONT_SIZE * ui_scale))
        self._shortcut_fonts: dict[int, pygame.font.Font] = {}
        self._shortcut_labels: dict[tuple[str, int], pygame.Surface] = {}

    # ── placement mode ────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, mouse_pos: tuple) -> None:
        """The grid and the preview, while a tower is being placed."""
        if not self._controller.buying_tower_type:
            return
        self._draw_grid_overlay(surface)
        self._draw_cursor_preview(surface, mouse_pos)

    def _draw_grid_overlay(self, surface: pygame.Surface) -> None:
        # Only the tiles inside the viewport: blitting the whole 47x34 grid
        # every frame cost more than the rest of the frame combined.
        scaled_enable = self._camera.scale_image(self._enable)
        scaled_block = self._camera.scale_image(self._block)
        view = self._game_area
        top_left = self._camera.screen_to_world(view.topleft)
        bottom_right = self._camera.screen_to_world(view.bottomright)
        rows, cols = self._controller.grid_size
        first_col = max(0, int(top_left.x // TILE_SIZE))
        first_row = max(0, int(top_left.y // TILE_SIZE))
        last_col = min(cols - 1, int(bottom_right.x // TILE_SIZE))
        last_row = min(rows - 1, int(bottom_right.y // TILE_SIZE))
        blits: list[tuple] = []
        for row_idx in range(first_row, last_row + 1):
            for col_idx in range(first_col, last_col + 1):
                screen = self._camera.world_to_screen(
                    (col_idx * TILE_SIZE, row_idx * TILE_SIZE)
                )
                tile = (
                    scaled_enable
                    if self._controller.is_placeable(row_idx, col_idx)
                    else scaled_block
                )
                blits.append((tile, screen, None, ALPHA_BLIT))
        surface.blits(blits, doreturn=False)

    def _draw_cursor_preview(self, surface: pygame.Surface, mouse_pos: tuple) -> None:
        index = self._image_index()
        if not self._game_area.collidepoint(mouse_pos):
            self._draw_off_map_preview(surface, mouse_pos, index)
            return
        row, col = self._controller.tile_at(mouse_pos)
        tile_blocked = not self._controller.is_placeable(row, col)
        self._draw_tile_preview(surface, index, row, col, tile_blocked)
        self._draw_preview_ring(surface, row, col, tile_blocked)

    def _image_index(self) -> int:
        """Which of `_tower_images` shows the tower being placed."""
        buying = self._controller.buying_tower_type
        if buying == PLANE_TYPE and self._game_state.planes_upgraded:
            return UPGRADED_PLANE_IMAGE
        return buying - 1

    def _draw_off_map_preview(
        self, surface: pygame.Surface, mouse_pos: tuple, index: int
    ) -> None:
        """Over the HUD or the window's edge: the picture at its own size,
        centered on the mouse, over the clip that keeps the map's drawing
        inside the game area (lifted for it and restored)."""
        mx, my = mouse_pos
        old_clip = surface.get_clip()
        surface.set_clip(None)
        surface.blit(self._tower_images[index], (mx - HALF_TILE, my - HALF_TILE))
        surface.set_clip(old_clip)

    def _draw_tile_preview(
        self,
        surface: pygame.Surface,
        index: int,
        row: int,
        col: int,
        tile_blocked: bool,
    ) -> None:
        """The tower's picture on its tile, tinted red if it can't be built."""
        images = self._blocked_tower_images if tile_blocked else self._tower_images
        scaled_tower = self._camera.scale_image(images[index])
        cell_top_left = self._camera.world_to_screen((col * TILE_SIZE, row * TILE_SIZE))
        surface.blit(scaled_tower, cell_top_left)

    def _draw_preview_ring(
        self, surface: pygame.Surface, row: int, col: int, tile_blocked: bool
    ) -> None:
        """The level-1 range (and blind spot) around the tile, red when the
        tile is blocked or the tower unaffordable, else green."""
        buying = self._controller.buying_tower_type
        scale = self._camera.scale
        radius = int(self._tower_config.range_at(buying, 1) * scale)
        min_radius = int(self._tower_config.min_range_at(buying, 1) * scale)
        center = self._camera.world_to_screen(
            (col * TILE_SIZE + HALF_TILE, row * TILE_SIZE + HALF_TILE)
        )
        blocked = tile_blocked or not self._controller.can_afford(buying)
        outline = (255, 0, 0, 120) if blocked else (0, 200, 0, 120)
        draw_range_ring(surface, center, radius, outline, 5, min_radius)

    # ── key badges ────────────────────────────────────────────────────────────

    def _shortcut_font(self, size: int) -> pygame.font.Font:
        font = self._shortcut_fonts.get(size)
        if font is None:
            font = pygame.font.Font(self._assets.font_path("anton"), size)
            self._shortcut_fonts[size] = font
        return font

    def _shortcut_label(self, text: str, max_width: int) -> pygame.Surface:
        """`text` for a badge, shrunk or cut to fit `max_width` (kept per text, so
        a language switch or a rebind just asks for another one)."""
        label = self._shortcut_labels.get((text, max_width))
        if label is None:
            label = self._shortcut_labels[(text, max_width)] = fit_text(
                self._shortcut_font,
                text,
                SHORTCUT_TEXT_COLOR,
                max_width,
                self._shortcut_font_size,
                self._shortcut_min_font_size,
            )
        return label

    def draw_shortcuts(self, surface: pygame.Surface) -> None:
        """The badge over each buy button, naming the key that picks it now."""
        radius = self._shortcut_radius
        for i, action in enumerate(TOWER_ACTIONS):
            btn = self._panel_manager["game"][f"buy_tower_{i + 1}"]
            text = key_label(self._key_bindings.key_for(action))
            label = self._shortcut_label(text, btn.rect.width - radius)
            left, top = btn.rect.topleft
            badge = pygame.Rect(
                int(left + self._shortcut_offset[0]),
                int(top + self._shortcut_offset[1]),
                max(2 * radius, label.get_width() + radius),
                2 * radius,
            )
            if badge.width == 2 * radius:  # a digit: the round badge
                pygame.draw.circle(surface, SHORTCUT_BG_COLOR, badge.center, radius)
                pygame.draw.circle(
                    surface,
                    SHORTCUT_BORDER_COLOR,
                    badge.center,
                    radius,
                    self._shortcut_border,
                )
            else:  # a longer name: the same badge, stretched
                pygame.draw.rect(
                    surface, SHORTCUT_BG_COLOR, badge, border_radius=radius
                )
                pygame.draw.rect(
                    surface,
                    SHORTCUT_BORDER_COLOR,
                    badge,
                    self._shortcut_border,
                    border_radius=radius,
                )
            surface.blit(label, label.get_rect(center=badge.center))
