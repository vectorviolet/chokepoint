from collections.abc import Callable

import pygame
from pygamine import PanelManager

from pygamine import Camera
from app.key_bindings import TOWER_ACTIONS, KeyBindings
from util.constants import TILE_SIZE
from domain.game_state import PLANE_TYPE, GameState, TowerConfig
from gameplay.combat.enemy import Enemy
from gameplay.tilemap import Tilemap
from gameplay.towers import BaseTower, PlaneTower
from ui.game_cursor import BUY_BUTTON, PLACE, SELECT
from ui.tower_actions import ActionButton, TowerActionButtons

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


class TowerPlacementController:
    """Input, selection and the purchase rules of tower placement: what a click
    picks, buys, sells or upgrades. What placement mode looks like is drawn by
    `ui.placement_overlay.PlacementOverlay`, which asks this class what a tile
    allows (`is_placeable()`)."""

    def __init__(
        self,
        towers: list[BaseTower],
        tower_config: TowerConfig,
        game_state: GameState,
        camera: Camera,
        panel_manager: PanelManager,
        tilemap: Tilemap,
        make_tower: Callable[[int, int, int], BaseTower],
        game_area: pygame.Rect,
        key_bindings: KeyBindings,
        action_buttons: TowerActionButtons,
        feedback=None,
        enemies: list | None = None,
        on_tower_sold=None,
        on_denied=None,
    ) -> None:
        """tower_config: the buy prices (and what the tower picker can afford).
        tilemap: the map's buildable grid, read on each use.
        make_tower(tower_type, row, col): builds the tower a purchase places.
        key_bindings: the number keys that pick a tower.
        action_buttons: the selected tower's sell and upgrade buttons, which a
        click on them acts through.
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
        is affordable."""
        self._towers = towers
        self._tower_config = tower_config
        self._game_state = game_state
        self._camera = camera
        self._panel_manager = panel_manager
        self._tilemap = tilemap
        self._make_tower = make_tower
        self._game_area = game_area
        self._key_bindings = key_bindings
        self._action_buttons = action_buttons
        self._feedback = feedback
        self._on_tower_sold = on_tower_sold
        self._on_denied = on_denied
        self.keep_placing = False
        self._enemies = enemies if enemies is not None else []

        self.buying_tower_type: int = 0
        self.cursor_col: int | None = None
        self.cursor_row: int | None = None
        self.tower_positions: set[tuple] = set()

    def update_cursor(self, mouse_pos: tuple) -> None:
        if self._game_area.collidepoint(mouse_pos):
            self.cursor_row, self.cursor_col = self.tile_at(mouse_pos)

    def tile_at(self, mouse_pos: tuple) -> tuple[int, int]:
        """The (row, col) of the map tile under `mouse_pos` (screen)."""
        world = self._camera.screen_to_world(mouse_pos)
        return int(world.y // TILE_SIZE), int(world.x // TILE_SIZE)

    def is_construct_mode(self) -> bool:
        return self.buying_tower_type != 0

    def cursor_target(self, mouse_pos: tuple) -> str | None:
        """What the mouse is over that changes the cursor, other than the widgets the
        panels' hover covers: BUY_BUTTON over a tower's buy button; on the map PLACE
        while a tower is being placed (a click places it) or SELECT over what a click
        selects or acts on (the selected tower's action buttons, then what a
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
        if self._on_selected_tower_buttons(mouse_pos):
            return SELECT
        # The click order of _handle_selection(): a plane, else an enemy (which
        # opens its HP, no hand), else a ground tower.
        if self.get_clicked_plane(mouse_pos):
            return SELECT
        if self.get_clicked_enemy(mouse_pos) is not None:
            return None
        return SELECT if self.get_clicked_tower() else None

    def _on_selected_tower_buttons(self, mouse_pos: tuple) -> bool:
        """Whether `mouse_pos` is on a button the selected
        tower shows (it must still be on the map)."""
        selected = self._game_state.selected_tower
        return (
            selected is not None
            and selected in self._towers
            and self._action_buttons.hits_button(selected, mouse_pos, self._camera)
        )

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
        if self._on_selected_tower_buttons(mouse_pos):
            return None  # a click sells or upgrades the selected tower instead
        plane = self.get_clicked_plane(mouse_pos)
        if plane is not None:
            return plane
        enemy = self.get_clicked_enemy(mouse_pos)
        if enemy is not None:
            return enemy
        return self._tower_on_tile(*self.tile_at(mouse_pos))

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
        elif not self.can_afford(tower_type):
            if self._on_denied is not None:
                self._on_denied(tower_type)
        else:
            self.buying_tower_type = tower_type
            self._game_state.selected_tower = None

    def _handle_tower_actions(self, mouse_pos: tuple) -> bool:
        """Upgrade, repair or sell the selected tower if its button was clicked.
        True when the click landed on one of those buttons (an upgrade or repair
        the money doesn't cover still counts: the click is for that button)."""
        tower = self._game_state.selected_tower
        if tower is None or tower not in self._towers:
            return False
        button = self._action_buttons.button_at(tower, mouse_pos, self._camera)
        if button is None:
            return False  # every action needs a click on its button
        if button is ActionButton.UPGRADE:
            tower.try_upgrade(self._game_state)
            return True
        if button is ActionButton.REPAIR:
            tower.try_repair(self._game_state)
            return True
        index = self._towers.index(tower)  # where it stood, if it's sold
        if tower.sell(self._game_state, self._towers):
            self._game_state.selected_tower = None
            if self._on_tower_sold is not None:
                self._on_tower_sold(tower, index)
            if self._feedback is not None:
                self._feedback.tower_sold(tower.position)
        return True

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
        row, col = self.tile_at(mouse_pos)
        if not self.is_placeable(row, col):
            return
        if not self.can_afford(self.buying_tower_type):
            return
        tower = self._make_tower(self.buying_tower_type, row, col)
        blocking = tower.get_blocking_position()
        if blocking is None:
            self._towers.append(tower)
        else:
            self._towers.insert(0, tower)
        self._game_state.decrease_money(tower.buy_price)
        if blocking is not None:
            # Taken at once, so a quick second click before the next tick
            # can't build on the same tile.
            self.tower_positions.add(blocking)
        if not (self.keep_placing and self.can_afford(self.buying_tower_type)):
            self.buying_tower_type = 0
        if self._feedback is not None:
            self._feedback.tower_placed(tower.position)

    def can_afford(self, tower_type: int) -> bool:
        return self._game_state.money >= self._tower_config.buy_price(tower_type)

    def _handle_buy_tower_buttons(self, event, mouse_pos: tuple) -> None:
        for i in range(4):
            btn = self._panel_manager["game"][f"buy_tower_{i + 1}"]
            if btn.is_clicked(event, mouse_pos):
                self._pick(i + 1)

    @property
    def grid_size(self) -> tuple[int, int]:
        """The map's (rows, cols) of tiles."""
        grid = self._tilemap.buildable_grid
        return len(grid), len(grid[0]) if grid else 0

    def is_placeable(self, row: int | None, col: int | None) -> bool:
        """Whether the tower being placed can go on tile (row, col): a plane
        anywhere, a ground tower on a buildable tile no tower stands on."""
        if self.buying_tower_type == PLANE_TYPE:
            return True
        if row is None or col is None:
            return False
        grid = self._tilemap.buildable_grid
        if not (0 <= row < len(grid) and 0 <= col < len(grid[0])):
            return False
        if not grid[row][col]:
            return False
        return (row, col) not in self.tower_positions
