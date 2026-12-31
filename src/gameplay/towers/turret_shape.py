"""The turrets' measures (#305): where a ground tower's turret and muzzle flash
are drawn, and where the missiles lie on a launcher. The picture of a turret is
made from them in turret_picture.py; the tower's `position` never moves.

The numbers are measured on the sprites (64 px pictures facing right), in world
px. The placement follows the sample picture of Kenney's Tower Defense
(Top-Down) pack: the turret's body, not its picture, is centered on the
platform, and the flash starts at the barrel's tip instead of covering it.
"""

from __future__ import annotations

from dataclasses import dataclass

from domain.game_state import CANNON_TYPE, GUN_TYPE, MISSILE_TYPE


@dataclass(frozen=True)
class TurretShape:
    # The picture's center is drawn this far forward of the tower's center,
    # along the way the barrel points: the turret turns around its body.
    shift: float = 0
    barrel_tip: float = 0  # from the picture's center forward to the tip
    barrel_spread: float = 0  # from the middle to each of two barrels; 0: one
    flash_start: float = 0  # from the flash picture's center back to its base
    flash_gap: float = 0  # between the barrel's tip and the flash
    # A launcher's missiles, in the order they are launched: the center of each
    # one's picture (forward, sideways) from the center of the launcher's.
    slots: tuple[tuple[float, float], ...] = ()
    # World px from the tower's center that the full launcher reaches, for one
    # with its missiles underneath; 0: they lie on top.
    covers_within: float = 0

    @property
    def tip(self) -> float:
        """From the tower's center forward to the barrel's tip, as drawn."""
        return self.shift + self.barrel_tip

    @property
    def flash_center(self) -> float:
        """From the tower's center forward to the flash picture's center."""
        return self.tip + self.flash_gap + self.flash_start

    def slot(self, index: int) -> tuple[float, float]:
        """The center of a loaded missile's picture (forward, sideways) from the
        tower's center."""
        forward, sideways = self.slots[index]
        return self.shift + forward, sideways


_CENTERED = TurretShape()
_SHAPES: dict[tuple[int, int], TurretShape] = {
    (GUN_TYPE, 1): TurretShape(
        shift=4, barrel_tip=23, barrel_spread=6.5, flash_start=14
    ),
    (CANNON_TYPE, 1): TurretShape(shift=10, barrel_tip=27, flash_start=17, flash_gap=3),
    (CANNON_TYPE, 2): TurretShape(
        shift=10, barrel_tip=28, barrel_spread=6, flash_start=17, flash_gap=3
    ),
    (MISSILE_TYPE, 1): TurretShape(slots=((7, 0),)),
    (MISSILE_TYPE, 2): TurretShape(slots=((5, -9), (5, 9))),
    # Halfway to where the sample has it: farther out it would swing around the
    # platform as it turns. Levels 1 and 2 are centered as they are.
    (MISSILE_TYPE, 3): TurretShape(
        shift=12, slots=((10, -7), (10, 7)), covers_within=42
    ),
}


def turret_shape(tower_type: int, level: int) -> TurretShape:
    return _SHAPES.get((tower_type, level), _CENTERED)
