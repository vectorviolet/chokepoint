"""The area selection's rules (#294): which tiles are selected, what stands on them
and what each action would do and cost. No drawing and no input (ui.area_menu,
ui.area_overlay, app.area_events).

An `Area` is only tiles. What is in it is read from the battle each time it is
asked for, so a tower that is sold, wrecked or repaired meanwhile needs no
bookkeeping. Not saved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain.game_state import GROUND_TOWER_TYPES, GameState, TowerConfig
from gameplay.bulk import Offer, cheapest_first
from gameplay.towers import BaseTower
from gameplay.towers.wrecks import repair_all, wrecks

if TYPE_CHECKING:
    from gameplay.combat.tower_placement import TowerPlacementController
    from gameplay.tilemap import Obstacle, Tilemap

# The actions, as the menu lists them. Buying is one per tower type.
UPGRADE = "upgrade"
REPAIR = "repair"
CLEAR = "clear"
BUY = {tower_type: f"buy_{tower_type}" for tower_type in GROUND_TOWER_TYPES}
SELL = "sell"
ACTIONS = (UPGRADE, REPAIR, CLEAR, *BUY.values(), SELL)


@dataclass(frozen=True)
class Area:
    """The tiles from `start` (where the drag began) to `end`, both (row, col)
    and both included. `whole_map` (Ctrl+A) is every tower and wreck wherever it
    stands, and neither obstacles nor free tiles."""

    start: tuple[int, int]
    end: tuple[int, int]
    whole_map: bool = False

    @property
    def rows(self) -> range:
        return _span(self.start[0], self.end[0])

    @property
    def cols(self) -> range:
        return _span(self.start[1], self.end[1])

    def tiles(self) -> list[tuple[int, int]]:
        """Row by row from the corner where the drag began."""
        rows = self.rows if self.start[0] <= self.end[0] else reversed(self.rows)
        cols = self.cols if self.start[1] <= self.end[1] else self.cols[::-1]
        return [(row, col) for row in rows for col in cols]


def _span(a: int, b: int) -> range:
    return range(min(a, b), max(a, b) + 1)


WHOLE_MAP = Area((0, 0), (0, 0), whole_map=True)


@dataclass(frozen=True)
class Contents:
    """What is in an area now."""

    towers: tuple[BaseTower, ...] = ()  # standing
    wrecks: tuple[BaseTower, ...] = ()
    obstacles: tuple[Obstacle, ...] = ()  # the clearable ones
    free: tuple[tuple[int, int], ...] = ()  # in the order buying fills them

    @property
    def is_empty(self) -> bool:
        return not (self.towers or self.wrecks or self.obstacles or self.free)


class AreaRules:
    def __init__(
        self,
        game_state: GameState,
        towers: list[BaseTower],
        tilemap: Tilemap,
        tower_config: TowerConfig,
        controller: TowerPlacementController,
        on_cleared: Callable[[list], None],
    ) -> None:
        """towers: the battle's list (shared by reference). controller: builds and
        sells. on_cleared(centers): told where obstacles were cleared (world)."""
        self._game_state = game_state
        self._towers = towers
        self._tilemap = tilemap
        self._tower_config = tower_config
        self._controller = controller
        self._on_cleared = on_cleared
        # What of an area the map itself decides: read again only for another
        # area or after a clearing (the map then has a new grid).
        self._map_area: Area | None = None
        self._map_grid: list | None = None
        self._map_found: tuple = ((), ())

    # ── what is in an area ────────────────────────────────────────────────────

    def contents(self, area: Area) -> Contents:
        ground = [t for t in self._towers if t.has_actions]
        obstacles: tuple[Obstacle, ...] = ()
        open_tiles: tuple[tuple[int, int], ...] = ()
        if not area.whole_map:
            rows, cols = area.rows, area.cols
            ground = [t for t in ground if t.row in rows and t.col in cols]
            obstacles, open_tiles = self._map_part(area)
        taken = {(t.row, t.col) for t in ground}
        return Contents(
            tuple(t for t in ground if not t.is_destroyed()),
            tuple(wrecks(ground)),
            obstacles,
            tuple(tile for tile in open_tiles if tile not in taken),
        )

    def _map_part(self, area: Area) -> tuple:
        """The area's clearable obstacles, and its tiles nothing on the map
        blocks (a tower may)."""
        grid = self._tilemap.buildable_grid
        if area != self._map_area or grid is not self._map_grid:
            obstacles = tuple(
                o for o in self._tilemap.obstacles if self._is_in(o, area)
            )
            open_tiles = tuple((r, c) for r, c in area.tiles() if grid[r][c])
            self._map_area, self._map_grid = area, grid
            self._map_found = (obstacles, open_tiles)
        return self._map_found

    def _is_in(self, obstacle: Obstacle, area: Area) -> bool:
        """Whether a clearable obstacle covers a tile of `area`."""
        if obstacle.kind is None:
            return False
        rows, cols = self._tilemap.cells(obstacle)
        return any(r in area.rows for r in rows) and any(c in area.cols for c in cols)

    # ── what each action would do ─────────────────────────────────────────────

    def offers(self, contents: Contents) -> dict[str, Offer]:
        """The actions with something to do, in the menu's order."""
        money = self._game_state.money
        upgradable = [t for t in contents.towers if not t.is_max_level()]
        offers = {
            UPGRADE: cheapest_first(upgradable, lambda t: t.upgrade_price, money),
            REPAIR: cheapest_first(contents.wrecks, lambda t: t.repair_price, money),
            CLEAR: cheapest_first(contents.obstacles, lambda o: o.kind.price, money),
        }
        for tower_type, action in BUY.items():
            offers[action] = self.buy_offer(tower_type, contents)
        sold = (*contents.towers, *contents.wrecks)
        refund = sum(t.sell_price for t in sold)
        offers[SELL] = Offer(sold, len(sold), refund, refund)
        return {action: offer for action, offer in offers.items() if offer.targets}

    def buy_offer(self, tower_type: int, contents: Contents) -> Offer:
        """A tower of `tower_type` on every free tile."""
        price = self._tower_config.buy_price(tower_type)
        count = min(len(contents.free), self._game_state.money // price)
        full_price = price * len(contents.free)
        return Offer(contents.free, count, price * count, full_price, price)

    # ── doing it ──────────────────────────────────────────────────────────────

    def run(self, action: str, area: Area) -> bool:
        """Does `action` on what is in `area` now, as much as the money covers,
        paid (or refunded) in one go. False when that was nothing."""
        offer = self.offers(self.contents(area)).get(action)
        if offer is None or offer.is_refused:
            return False
        if action == REPAIR:
            return repair_all(list(offer.targets), self._game_state) > 0
        if action == SELL:
            self._controller.sell_towers(offer.covered)
        elif action == UPGRADE:
            for tower in offer.covered:
                tower.upgrade()
            self._game_state.decrease_money(offer.price)
        elif action == CLEAR:
            self._tilemap.clear(*offer.covered)  # one call: the map is baked once
            self._game_state.decrease_money(offer.price)
            self._on_cleared([o.bounds.center for o in offer.covered])
        else:
            tower_type = next(t for t, name in BUY.items() if name == action)
            self._controller.build_towers(tower_type, offer.covered)
        return True
