from typing import TYPE_CHECKING

from domain.game_state import GROUND_TOWER_TYPES, PLANE_TYPE, TowerConfig
from gameplay.towers.base_tower import BaseTower
from gameplay.towers.ground_tower import GroundTower
from gameplay.towers.plane_tower import PlaneTower

if TYPE_CHECKING:
    from domain.protocols import SfxPlayer

# PLANE_TYPE and GROUND_TOWER_TYPES live in domain.game_state (the lowest layer,
# so that TowerConfig can use them); gameplay.towers re-exports them.
__all__ = ["GROUND_TOWER_TYPES", "PLANE_TYPE", "TowerFactory"]


class TowerFactory:
    """Creates the correct BaseTower subclass for a given tower type (OCP).

    Adding a new tower type only requires a new subclass and an entry here —
    no changes to callers.
    """

    @staticmethod
    def create(
        tower_type: int,
        row: int,
        col: int,
        config: TowerConfig,
        assets,
        audio: "SfxPlayer",
        map_width: int,
        level: int = 1,
    ) -> BaseTower:
        """A new tower at `level`: its sprite for that level and full HP."""
        tower: BaseTower
        if tower_type == PLANE_TYPE:
            tower = PlaneTower(tower_type, row, col, config, assets, audio, map_width)
        else:
            tower = GroundTower(tower_type, row, col, config, assets, audio)
        if level != 1:
            tower.level = level
            tower.load(assets.image_path(f"tower_{tower_type}_lvl{level}"))
            tower.hp = tower.max_hp
        return tower
