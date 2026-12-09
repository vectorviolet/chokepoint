from typing import TYPE_CHECKING

import pygame
from pygamine import ALPHA_BLIT
from pygamine import AssetManager
from pygamine import PanelManager

from pygamine import Camera
from app.key_bindings import TOWER_ACTIONS, KeyBindings
from app.key_names import key_label
from util.constants import TILE_SIZE, HALF_TILE
from domain.game_state import PLANE_TYPE, GameState, TowerConfig
from gameplay.combat.enemy import Enemy
from gameplay.towers import BaseTower, PlaneTower, TowerFactory
from ui.game_cursor import BUY_BUTTON, PLACE, SELECT
from ui.keycaps import fit_text
from ui.range_ring import draw_range_ring

if TYPE_CHECKING:
    from domain.protocols import SfxPlayer

# The number badges on the buy bar (they name the player's keys, 1-4 by default), at
# the authored layout's size (ui_scale 1); they are HUD, so they follow the UI scale
# (`TowerPlacementController.set_ui_scale`). A long key name widens its badge up to
# the buy button's width, then shrinks, then is cut.
SHORTCUT_RADIUS = 18
SHORTCUT_OFFSET = (-8, -8)
SHORTCUT_BORDER = 2
SHORTCUT_FONT_SIZE = 20
SHORTCUT_MIN_FONT_SIZE = 11
SHORTCUT_BG_COLOR = (30, 30, 30)
SHORTCUT_BORDER_COLOR = (255, 255, 255)
SHORTCUT_TEXT_COLOR = (255, 255, 255)

# World px added around an enemy's sprite rect when testing a click on it,
# so a moving enemy is easy to hit.
ENEMY_CLICK_PADDING = 8


def click_rect(sprite_rect: pygame.Rect) -> pygame.Rect:
    """The world area that picks an enemy or a plane: its sprite rect grown by
    ENEMY_CLICK_PADDING on every side."""
    pad = ENEMY_CLICK_PADDING * 2
    return sprite_rect.inflate(pad, pad)


def tile_rect(row: int, col: int) -> pygame.Rect:
    """The world area of a map tile: a click anywhere on it picks the ground
    tower that stands there."""
    return pygame.Rect(col * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE)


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


class TowerPlacementController:
    def __init__(
        self,
        towers: list[BaseTower],
        tower_config: TowerConfig,
        assets: AssetManager,
        audio: "SfxPlayer",
        game_state: GameState,
        camera: Camera,
        panel_manager: PanelManager,
        buildable_grid: list[list[bool]],
        map_width: int,
        game_area: pygame.Rect,
        key_bindings: KeyBindings,
        feedback=None,
        enemies: list | None = None,
        on_tower_sold=None,
        on_denied=None,
        ui_scale: float = 1.0,
    ) -> None:
        """key_bindings: the number keys that pick a tower (and the keys the 1-4
        badges show).
        feedback: told when a tower is placed or sold (a sound and an
        effect on its tile; see ui.place_sell_feedback), or None.
        on_tower_sold(tower, index): told when a tower is sold, with the
        index it had in `towers` (the battle keeps its shots flying), or None.
        enemies: the battle's enemy list (shared by reference), whose
        enemies a click can select to show their HP numbers.
        on_denied(tower_type): told when a tower the player can't afford is
        picked (its buy button or number key); the pick itself is refused.
        keep_placing: the "keep placing" toggle -- while on, placement mode
        stays on after a placement as long as another tower of the same type
        is affordable.
        ui_scale: the size of the HUD's 1-4 badges (see `set_ui_scale`)."""
        self._towers = towers
        self._tower_config = tower_config
        self._assets = assets
        self._audio = audio
        self._game_state = game_state
        self._camera = camera
        self._panel_manager = panel_manager
        self._buildable_grid = buildable_grid
        self._map_width = map_width
        self._game_area = game_area
        self._key_bindings = key_bindings
        self._feedback = feedback
        self._on_tower_sold = on_tower_sold
        self._on_denied = on_denied
        self.keep_placing = False
        self._enemies = enemies if enemies is not None else []

        self.buying_tower_type: int = 0
        self.cursor_col: int | None = None
        self.cursor_row: int | None = None
        self.tower_positions: set[tuple] = set()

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

    def update_cursor(self, mouse_pos: tuple) -> None:
        if self._game_area.collidepoint(mouse_pos):
            self.cursor_row, self.cursor_col = self._tile_at(mouse_pos)

    def _tile_at(self, mouse_pos: tuple) -> tuple[int, int]:
        """The (row, col) of the map tile under `mouse_pos` (screen)."""
        world = self._camera.screen_to_world(mouse_pos)
        return int(world.y // TILE_SIZE), int(world.x // TILE_SIZE)

    def is_construct_mode(self) -> bool:
        return self.buying_tower_type != 0

    def cursor_target(self, mouse_pos: tuple) -> str | None:
        """What the mouse is over that changes the cursor, other than the widgets the
        panels' hover covers: BUY_BUTTON over a tower's buy button; on the map PLACE
        while a tower is being placed (a click places it) or SELECT over what a click
        selects or acts on (the selected tower's upgrade and sell buttons, then what a
        click picks, in its order: a plane, else an enemy, which gets no hand, else a
        ground tower); else None. Nothing over the rest of the HUD or outside the map."""
        for i in range(4):
            btn = self._panel_manager["game"][f"buy_tower_{i + 1}"]
            if btn.active and btn.is_mouse_over(mouse_pos):
                return BUY_BUTTON
        if not self._game_area.collidepoint(mouse_pos) or self.is_over_ui(mouse_pos):
            return None
        if self.is_construct_mode():
            return PLACE
        selected = self._game_state.selected_tower
        if (
            selected is not None
            and selected in self._towers
            and selected.hits_action_button(mouse_pos, self._camera)
        ):
            return SELECT
        # The click order of _handle_selection(): a plane, else an enemy (which
        # opens its HP, no hand), else a ground tower.
        if self.get_clicked_plane(mouse_pos):
            return SELECT
        if self.get_clicked_enemy(mouse_pos) is not None:
            return None
        return SELECT if self.get_clicked_tower() else None

    def get_clicked_tower(self) -> BaseTower | None:
        return self._tower_on_tile(self.cursor_row, self.cursor_col)

    def _tower_on_tile(self, row: int | None, col: int | None) -> BaseTower | None:
        for tower in self._towers:
            if tower.get_blocking_position() is None:
                continue  # a plane: it has flown off its tile and can't be selected or sold
            if col == tower.col and row == tower.row:
                return tower
        return None

    def object_at(self, mouse_pos: tuple) -> BaseTower | Enemy | None:
        """What a click on the map at `mouse_pos` (screen) would pick, in
        _handle_selection()'s order: a plane, else an enemy, else a ground
        tower; None over the HUD, over the selected tower's sell or upgrade
        button (a click there acts on that tower), outside the map and while a
        tower is being placed (the click places it instead). Changes nothing."""
        if (
            self.is_construct_mode()
            or not self._game_area.collidepoint(mouse_pos)
            or self.is_over_ui(mouse_pos)
        ):
            return None
        selected = self._game_state.selected_tower
        if (
            selected is not None
            and selected in self._towers
            and selected.hits_action_button(mouse_pos, self._camera)
        ):
            return None  # a click sells or upgrades the selected tower instead
        plane = self.get_clicked_plane(mouse_pos)
        if plane is not None:
            return plane
        enemy = self.get_clicked_enemy(mouse_pos)
        if enemy is not None:
            return enemy
        return self._tower_on_tile(*self._tile_at(mouse_pos))

    def get_clicked_enemy(self, mouse_pos: tuple):
        """The enemy under `mouse_pos` (screen), or None. An enemy is hit
        when the click is inside its sprite rect grown by
        ENEMY_CLICK_PADDING on every side; of several hit, the one drawn on
        top (the latest in the enemy list) wins."""
        if not self._game_area.collidepoint(mouse_pos):
            return None
        world = self._camera.screen_to_world(mouse_pos)
        point = (int(world.x), int(world.y))
        for enemy in reversed(self._enemies):
            if click_rect(enemy.rect).collidepoint(point):
                return enemy
        return None

    def get_clicked_plane(self, mouse_pos: tuple) -> BaseTower | None:
        """The flying tower (plane) under `mouse_pos` (screen), or None. Hit
        like an enemy: inside its sprite rect grown by ENEMY_CLICK_PADDING
        on every side; of several hit, the one drawn on top (the latest in
        the tower list) wins."""
        if not self._game_area.collidepoint(mouse_pos):
            return None
        world = self._camera.screen_to_world(mouse_pos)
        point = (int(world.x), int(world.y))
        for tower in reversed(self._towers):
            if not isinstance(tower, PlaneTower):
                continue
            if click_rect(tower.sprite_rect()).collidepoint(point):
                return tower
        return None

    def handle_event(
        self, event, mouse_pos: tuple, *, ended_drag: bool = False
    ) -> None:
        """`ended_drag`: `event` is the release that ended a right-drag pan,
        which is no right-click (it cancels nothing)."""
        self._handle_buy_tower_buttons(event, mouse_pos)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.is_over_ui(mouse_pos):
                return
            # A click on the selected tower's own upgrade/sell button keeps
            # it selected (and its info panel open) rather than counting as
            # a click elsewhere.
            # While placing, the click places a tower: it can't sell or
            # upgrade a selected tower (a pick clears the selection, so this
            # is only a safeguard).
            if self.is_construct_mode() or not self._handle_tower_actions(mouse_pos):
                self._handle_selection(mouse_pos)
            self._handle_tower_purchase(mouse_pos)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 3 and not ended_drag:
            self.cancel()
        if event.type == pygame.KEYDOWN:
            self._handle_tower_hotkey(event)

    def cancel(self) -> None:
        """Right click: drop the tower being placed and any selection."""
        self.buying_tower_type = 0
        self._game_state.selected_tower = None
        self._game_state.selected_enemy = None

    def is_over_ui(self, mouse_pos: tuple) -> bool:
        """Whether `mouse_pos` is on an active, visible HUD object."""
        for obj in self._panel_manager["game"].values():
            if hasattr(obj, "active") and not obj.active:
                continue
            if not getattr(obj, "visible", True):
                continue  # slid out of view with the rest of the HUD
            rect = getattr(obj, "rect", None)
            if rect is not None and rect.collidepoint(mouse_pos):
                return True
        return False

    def _handle_tower_hotkey(self, event) -> None:
        for tower_type, action in enumerate(TOWER_ACTIONS, start=1):
            if self._key_bindings.is_action(event, action):
                self._pick(tower_type)
                return

    def _pick(self, tower_type: int) -> None:
        """A buy button or number key: picks that tower for placement, or
        drops it if it's the one being placed. A tower the player can't
        afford can't be picked: the current placement (if any) stays and
        on_denied is told instead. A successful pick also deselects the
        selected tower (closing its info panel)."""
        if self.buying_tower_type == tower_type:
            self.buying_tower_type = 0
        elif not self._can_afford(tower_type):
            if self._on_denied is not None:
                self._on_denied(tower_type)
        else:
            self.buying_tower_type = tower_type
            self._game_state.selected_tower = None

    def _handle_tower_actions(self, mouse_pos: tuple) -> bool:
        """Upgrade/sell the selected tower if its button was clicked. True
        when the click landed on one of those buttons."""
        tower = self._game_state.selected_tower
        if tower is None or tower not in self._towers:
            return False
        hit = tower.hits_action_button(mouse_pos, self._camera)
        if not hit:
            return False  # sell and upgrade both need a click on their button
        index = self._towers.index(tower)  # where it stood, if it's sold
        tower.sell(mouse_pos, self._game_state, self._towers, self._camera)
        tower.upgrade(mouse_pos, self._game_state, self._camera)
        if tower not in self._towers:  # sold
            self._game_state.selected_tower = None
            if self._on_tower_sold is not None:
                self._on_tower_sold(tower, index)
            if self._feedback is not None:
                self._feedback.tower_sold(tower.position)
        return hit

    def _handle_selection(self, mouse_pos: tuple) -> None:
        """A click on the map (not in placement mode): a plane under the
        cursor is selected first, as planes fly over everything; else an
        enemy, as enemies are drawn over ground towers; else a ground tower;
        else the click clears both selections. A plane or a ground tower
        clicked again while selected is deselected."""
        if self.is_construct_mode():
            return  # the click places a tower instead
        plane = self.get_clicked_plane(mouse_pos)
        if plane is not None:
            self._game_state.selected_enemy = None
            is_selected = self._game_state.selected_tower is plane
            self._game_state.selected_tower = None if is_selected else plane
            return
        enemy = self.get_clicked_enemy(mouse_pos)
        if enemy is not None:
            self._game_state.selected_enemy = enemy
            self._game_state.selected_tower = None  # closes the tower info panel
            return
        self._game_state.selected_enemy = None
        self._handle_tower_selection()

    def _handle_tower_selection(self) -> None:
        clicked = self.get_clicked_tower()
        if not clicked:
            self._game_state.selected_tower = None
            return
        is_selected = self._game_state.selected_tower is clicked
        self._game_state.selected_tower = None if is_selected else clicked

    def _handle_tower_purchase(self, mouse_pos: tuple) -> None:
        """Place the tower being bought on the clicked tile (worked out from
        the click itself, not from the last frame's cursor). Placement mode
        then ends, unless the keep-placing toggle is on and another tower of
        the same type is still affordable (the toggle itself stays on)."""
        if not self._game_area.collidepoint(mouse_pos) or not self.buying_tower_type:
            return
        row, col = self._tile_at(mouse_pos)
        if not self._is_placeable(row, col):
            return
        if not self._can_afford(self.buying_tower_type):
            return
        tower = TowerFactory.create(
            self.buying_tower_type,
            row,
            col,
            self._tower_config,
            self._assets,
            self._audio,
            self._map_width,
        )
        if tower.get_blocking_position() is None:
            self._towers.append(tower)
        else:
            self._towers.insert(0, tower)
        self._game_state.decrease_money(tower.buy_price)
        blocking = tower.get_blocking_position()
        if blocking is not None:
            # Taken at once, so a quick second click before the next tick
            # can't build on the same tile.
            self.tower_positions.add(blocking)
        if not (self.keep_placing and self._can_afford(self.buying_tower_type)):
            self.buying_tower_type = 0
        if self._feedback is not None:
            self._feedback.tower_placed(tower.position)

    def _can_afford(self, tower_type: int) -> bool:
        return self._game_state.money >= self._tower_config.buy_price(tower_type)

    def _handle_buy_tower_buttons(self, event, mouse_pos: tuple) -> None:
        for i in range(4):
            btn = self._panel_manager["game"][f"buy_tower_{i + 1}"]
            if btn.is_clicked(event, mouse_pos):
                self._pick(i + 1)

    def draw(self, surface: pygame.Surface, mouse_pos: tuple) -> None:
        if not self.buying_tower_type:
            return
        self._draw_grid_overlay(surface)
        self._draw_cursor_preview(surface, mouse_pos)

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

    def _is_placeable(self, row: int | None, col: int | None) -> bool:
        if self.buying_tower_type == PLANE_TYPE:
            return True
        if row is None or col is None:
            return False
        if not (
            0 <= row < len(self._buildable_grid)
            and 0 <= col < len(self._buildable_grid[0])
        ):
            return False
        if not self._buildable_grid[row][col]:
            return False
        return (row, col) not in self.tower_positions

    def _draw_grid_overlay(self, surface: pygame.Surface) -> None:
        # Only the tiles inside the viewport: blitting the whole 47x34 grid
        # every frame cost more than the rest of the frame combined.
        scaled_enable = self._camera.scale_image(self._enable)
        scaled_block = self._camera.scale_image(self._block)
        view = self._game_area
        top_left = self._camera.screen_to_world(view.topleft)
        bottom_right = self._camera.screen_to_world(view.bottomright)
        rows = len(self._buildable_grid)
        cols = len(self._buildable_grid[0]) if rows else 0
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
                    if self._is_placeable(row_idx, col_idx)
                    else scaled_block
                )
                blits.append((tile, screen, None, ALPHA_BLIT))
        surface.blits(blits, doreturn=False)

    def _draw_cursor_preview(self, surface: pygame.Surface, mouse_pos: tuple) -> None:
        index = (
            UPGRADED_PLANE_IMAGE
            if self.buying_tower_type == PLANE_TYPE and self._game_state.planes_upgraded
            else self.buying_tower_type - 1
        )
        mx, my = mouse_pos
        if not self._game_area.collidepoint(mouse_pos):
            old_clip = surface.get_clip()
            surface.set_clip(None)
            surface.blit(self._tower_images[index], (mx - HALF_TILE, my - HALF_TILE))
            surface.set_clip(old_clip)
            return

        row, col = self._tile_at(mouse_pos)
        tile_blocked = not self._is_placeable(row, col)
        images = self._blocked_tower_images if tile_blocked else self._tower_images
        scaled_tower = self._camera.scale_image(images[index])
        cell_top_left = self._camera.world_to_screen((col * TILE_SIZE, row * TILE_SIZE))
        surface.blit(scaled_tower, cell_top_left)

        world_range = self._tower_config.range_at(self.buying_tower_type, 1)
        scaled_range = int(world_range * self._camera.scale)
        world_min_range = self._tower_config.min_range_at(self.buying_tower_type, 1)
        scaled_min_range = int(world_min_range * self._camera.scale)
        center = self._camera.world_to_screen(
            (
                col * TILE_SIZE + HALF_TILE,
                row * TILE_SIZE + HALF_TILE,
            )
        )
        buy_price = self._tower_config.buy_price(self.buying_tower_type)
        cannot_afford = self._game_state.money < buy_price
        blocked = tile_blocked or cannot_afford
        self._blit_range_ring(surface, center, scaled_range, blocked, scaled_min_range)

    @staticmethod
    def _blit_range_ring(
        surface: pygame.Surface,
        center,
        radius: int,
        blocked: bool,
        min_radius: int = 0,
    ) -> None:
        outline = (255, 0, 0, 120) if blocked else (0, 200, 0, 120)
        draw_range_ring(surface, center, radius, outline, 5, min_radius)
