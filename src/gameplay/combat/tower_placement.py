from collections.abc import Callable, Sequence

import pygame
from pygamine import PanelManager

from pygamine import Camera
from app.key_bindings import TOWER_ACTIONS, KeyBindings
from util.constants import TILE_SIZE
from domain.game_state import GROUND_TOWER_TYPES, GameState, TowerConfig
from gameplay.combat.enemy import Enemy
from gameplay.combat.shots import is_over_map
from gameplay.tilemap import Obstacle, Tilemap
from gameplay.towers import BaseTower, PlaneTower
from ui.game_cursor import BUY_BUTTON, PLACE, SELECT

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
        feedback=None,
        enemies: list | None = None,
        on_tower_sold=None,
        on_denied=None,
    ) -> None:
        """tower_config: the buy prices (and what the tower picker can afford).
        tilemap: the map's buildable grid, read on each use.
        make_tower(tower_type, row, col): builds the tower a purchase places.
        key_bindings: the number keys that pick a tower.
        feedback: told when a tower is placed or sold (a sound and an
        effect on its tile; see ui.place_sell_feedback), or None.
        on_tower_sold(tower, index): told when a tower is sold, with the
        index it had in `towers` (the battle keeps its shots flying), or None.
        enemies: the battle's enemy list (shared by reference), whose
        enemies a click can select to show their HP numbers.
        on_denied(tower_type): told when something the player can't afford is
        asked for, which is refused: a tower picked (its buy button or number
        key), or the selected tower's upgrade or repair.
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
        self._feedback = feedback
        self._on_tower_sold = on_tower_sold
        self._on_denied = on_denied
        self.keep_placing = False
        # HUD drawn outside the panels (the air strike's button and panel).
        self.extra_ui: Callable[[tuple], bool] | None = None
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
        selects (in its order: a plane, else an enemy, which gets no hand, else a
        ground tower, else a clearable obstacle); else None. Nothing over the rest of
        the HUD or outside the map."""
        for tower_type in GROUND_TOWER_TYPES:
            btn = self._panel_manager["game"][f"buy_tower_{tower_type}"]
            if btn.active and btn.is_mouse_over(mouse_pos):
                return BUY_BUTTON
        if not self._game_area.collidepoint(mouse_pos) or self.is_over_ui(mouse_pos):
            return None
        if self.is_construct_mode():
            return PLACE
        # The click order of _handle_selection(): a plane, else an enemy (which
        # opens its HP, no hand), else a ground tower.
        if self.get_clicked_plane(mouse_pos):
            return SELECT
        if self.get_clicked_enemy(mouse_pos) is not None:
            return None
        if self.get_clicked_tower() or self.get_clicked_obstacle(mouse_pos):
            return SELECT
        return None

    def get_clicked_tower(self) -> BaseTower | None:
        return self._tower_on_tile(self.cursor_row, self.cursor_col)

    def _tower_on_tile(self, row: int | None, col: int | None) -> BaseTower | None:
        for tower in self._towers:
            if tower.get_blocking_position() is None:
                continue  # a plane: it has flown off its tile and can't be selected or sold
            if col == tower.col and row == tower.row:
                return tower
        return None

    def get_clicked_obstacle(self, mouse_pos: tuple) -> Obstacle | None:
        """The clearable obstacle on the map tile under `mouse_pos` (screen)."""
        if not self._game_area.collidepoint(mouse_pos):
            return None
        return self._tilemap.clearable_at(*self.tile_at(mouse_pos))

    def object_at(self, mouse_pos: tuple) -> BaseTower | Enemy | Obstacle | None:
        """What a click on the map at `mouse_pos` (screen) would pick, in
        _handle_selection()'s order: a plane, else an enemy, else a ground
        tower, else a clearable obstacle; None over the HUD, outside the map and while a
        tower is being placed (the click places it instead). Changes nothing."""
        if (
            self.is_construct_mode()
            or not self._game_area.collidepoint(mouse_pos)
            or self.is_over_ui(mouse_pos)
        ):
            return None
        plane = self.get_clicked_plane(mouse_pos)
        if plane is not None:
            return plane
        enemy = self.get_clicked_enemy(mouse_pos)
        if enemy is not None:
            return enemy
        tower = self._tower_on_tile(*self.tile_at(mouse_pos))
        return tower or self.get_clicked_obstacle(mouse_pos)

    def get_clicked_enemy(self, mouse_pos: tuple):
        """The enemy under `mouse_pos` (screen), or None. An enemy is hit
        when the click is inside its sprite rect grown by
        ENEMY_CLICK_PADDING on every side; of several hit, the one drawn on
        top (a plane, else the latest in the enemy list) wins. A plane outside the
        map can't be hit."""
        if not self._game_area.collidepoint(mouse_pos):
            return None
        world = self._camera.screen_to_world(mouse_pos)
        point = (int(world.x), int(world.y))
        hit = [
            e
            for e in self._enemies
            if click_rect(e.rect).collidepoint(point) and is_over_map(e, self._tilemap)
        ]
        planes = [e for e in hit if e.is_flying]
        return (planes or hit or [None])[-1]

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
        which is no right-click (it cancels nothing). A quick, short
        press is a click even if it moved; the caller decides that."""
        self._handle_buy_tower_buttons(event, mouse_pos)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.is_over_ui(mouse_pos):
                return
            self._handle_selection(mouse_pos)
            self._handle_tower_purchase(mouse_pos)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 3 and not ended_drag:
            self.cancel()
        if event.type == pygame.KEYDOWN:
            self._handle_tower_hotkey(event)

    def cancel(self) -> None:
        """Right click: drop the tower being placed and any selection."""
        self.buying_tower_type = 0
        self.deselect()

    def deselect(self) -> None:
        """Nothing is selected any more."""
        self._game_state.selected_tower = None
        self._game_state.selected_enemy = None
        self._game_state.selected_obstacle = None
        self._game_state.selected_area = None

    def has_something_to_cancel(self) -> bool:
        """Whether `cancel()` would change anything."""
        state = self._game_state
        return bool(
            self.buying_tower_type
            or state.selected_tower
            or state.selected_enemy
            or state.selected_obstacle
            or state.selected_area
        )

    def is_over_ui(self, mouse_pos: tuple) -> bool:
        """Whether `mouse_pos` is on an active, visible HUD object."""
        if self.extra_ui is not None and self.extra_ui(mouse_pos):
            return True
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
        # The fourth tower key is the air strike's (app.skill_events).
        for tower_type, action in zip(GROUND_TOWER_TYPES, TOWER_ACTIONS):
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
            self._game_state.selected_obstacle = None
            self._game_state.selected_area = None

    def upgrade_or_repair_selected(self) -> bool:
        """Upgrades the selected tower, or repairs it if it is a wreck. True when
        it did; without the money, on_denied is told. Nothing without a selected
        tower that has actions, or for a standing one at its max level."""
        tower = self._game_state.selected_tower
        if tower is None or tower not in self._towers or not tower.has_actions:
            return False
        wreck = tower.is_destroyed()
        if not wreck and tower.is_max_level():
            return False
        price = tower.repair_price if wreck else tower.upgrade_price
        if self._game_state.money < price:
            if self._on_denied is not None:
                self._on_denied(tower.tower_type)
            return False
        if wreck:
            return tower.try_repair(self._game_state)
        return tower.try_upgrade(self._game_state)

    def sell_selected(self) -> bool:
        """Sells the selected tower and clears the selection. True when it did."""
        tower = self._game_state.selected_tower
        if tower is None or tower not in self._towers:
            return False
        index = self._towers.index(tower)  # where it stood, if it's sold
        if not tower.sell(self._game_state, self._towers):
            return False
        self._game_state.selected_tower = None
        if self._on_tower_sold is not None:
            self._on_tower_sold(tower, index)
        if self._feedback is not None:
            self._feedback.tower_sold(tower.position)
        return True

    def clear_selected_obstacle(self) -> bool:
        """Pays for and removes the selected obstacle, and clears the selection.
        True when it did; without the money, on_denied is told."""
        obstacle = self._game_state.selected_obstacle
        if obstacle is None or obstacle not in self._tilemap.obstacles:
            return False
        assert obstacle.kind is not None  # only a clearable one can be selected
        if self._game_state.money < obstacle.kind.price:
            if self._on_denied is not None:
                self._on_denied(None)
            return False
        self._tilemap.clear(obstacle)
        self._game_state.selected_obstacle = None
        self._game_state.decrease_money(obstacle.kind.price)
        if self._feedback is not None:
            self._feedback.obstacle_cleared(obstacle.bounds.center)
        return True

    def _handle_selection(self, mouse_pos: tuple) -> None:
        """A click on the map (not in placement mode): a plane under the
        cursor is selected first, as planes fly over everything; else an
        enemy, as enemies are drawn over ground towers; else a ground tower;
        else a clearable obstacle; else the click clears the selection. A plane,
        a ground tower or an obstacle clicked again while selected is deselected."""
        if self.is_construct_mode():
            return  # the click places a tower instead
        previous = self._game_state.selected_obstacle
        self._game_state.selected_obstacle = None
        self._game_state.selected_area = None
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
        if self.get_clicked_tower() is None:
            obstacle = self.get_clicked_obstacle(mouse_pos)
            if obstacle is not previous:
                self._game_state.selected_obstacle = obstacle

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
        self.build_towers(self.buying_tower_type, [(row, col)])
        self.end_placement()

    def end_placement(self) -> None:
        """After a placement: placement mode ends, unless the keep-placing toggle
        is on and another tower of the same type is still affordable."""
        if not (self.keep_placing and self.can_afford(self.buying_tower_type)):
            self.buying_tower_type = 0

    def build_towers(self, tower_type: int, tiles: Sequence[tuple[int, int]]) -> None:
        """Builds a tower on each (row, col) of `tiles`, which must be placeable
        and paid for by the balance: one payment, one sound."""
        built = [self._make_tower(tower_type, row, col) for row, col in tiles]
        for tower in built:
            blocking = tower.get_blocking_position()
            if blocking is None:
                self._towers.append(tower)
                continue
            self._towers.insert(0, tower)
            # Taken at once, so a quick second click before the next tick
            # can't build on the same tile.
            self.tower_positions.add(blocking)
        self._game_state.decrease_money(sum(tower.buy_price for tower in built))
        if self._feedback is not None:
            self._feedback.tower_placed(*(tower.position for tower in built))

    def sell_towers(self, towers: Sequence[BaseTower]) -> None:
        """Sells all of `towers` (ground towers and wrecks): one refund, one
        sound. Their shots in flight carry on."""
        refund = sum(tower.sell_price for tower in towers)
        for tower in towers:
            index = self._towers.index(tower)
            del self._towers[index]
            self.tower_positions.discard((tower.row, tower.col))
            if self._on_tower_sold is not None:
                self._on_tower_sold(tower, index)
        self._game_state.increase_money(refund)
        if self._feedback is not None:
            self._feedback.tower_sold(*(tower.position for tower in towers))

    def can_afford(self, tower_type: int) -> bool:
        return self._game_state.money >= self._tower_config.buy_price(tower_type)

    def _handle_buy_tower_buttons(self, event, mouse_pos: tuple) -> None:
        for tower_type in GROUND_TOWER_TYPES:
            btn = self._panel_manager["game"][f"buy_tower_{tower_type}"]
            if btn.is_clicked(event, mouse_pos):
                self._pick(tower_type)

    @property
    def grid_size(self) -> tuple[int, int]:
        """The map's (rows, cols) of tiles."""
        grid = self._tilemap.buildable_grid
        return len(grid), len(grid[0]) if grid else 0

    def is_placeable(self, row: int | None, col: int | None) -> bool:
        """Whether the tower being placed can go on tile (row, col): a
        buildable tile no tower stands on."""
        if row is None or col is None:
            return False
        grid = self._tilemap.buildable_grid
        if not (0 <= row < len(grid) and 0 <= col < len(grid[0])):
            return False
        if not grid[row][col]:
            return False
        return (row, col) not in self.tower_positions
