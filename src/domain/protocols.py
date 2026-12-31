from functools import lru_cache
from typing import TYPE_CHECKING, Any, Protocol, TypeGuard, runtime_checkable

if TYPE_CHECKING:
    from gameplay.combat.targeting import TowerGrid


class IGameContext(Protocol):
    """Minimal interface required by enemies and projectiles during gameplay.

    Any object that has these members can be passed as a context — the full
    Game class satisfies this protocol, but so can lightweight test stubs.
    """

    enemies: list
    towers: list
    # This tick's grid of `towers` while enemies update (tanks look for the
    # nearest tower in it); None the rest of the time, and for a context
    # that keeps none. A tank then builds its own grid.
    tower_grid: "TowerGrid | None"

    # Read-only: a context may compute them (BattleSimulation does) or
    # store them as plain attributes (test stubs do).
    @property
    def speed(self) -> int: ...

    @property
    def time_ms(self) -> float: ...

    @property
    def map_width(self) -> int: ...

    @property
    def map_height(self) -> int: ...

    def enemy_killed(self, enemy) -> None:
        """Pays out a kill (the enemy is already removed)."""
        ...

    def bomb_landed(self, position, radius: float) -> None:
        """A bomb landed at `position` (its splash damage already dealt);
        shows its explosion and plays its sound."""
        ...

    def target_hit(self, target, hit_from) -> None:
        """`target` (an enemy or a tower) took a hit from a shot or bomb at
        `hit_from` (world); shows the hit. Cosmetic only."""
        ...

    def tower_destroyed(self, tower) -> None:
        """`tower`'s HP just ran out (the battle removes it on its next
        tick); shows its death effect. Cosmetic only."""
        ...

    def cannon_fired(self, tower) -> None:
        """The cannon `tower` just fired (once per shot, not per barrel); shows
        its smoke. Cosmetic only."""
        ...

    def missile_moved(self, missile) -> None:
        """`missile` flew on this tick; shows its smoke trail. Cosmetic only."""
        ...


@runtime_checkable
class ArmedEnemy(Protocol):
    """An enemy that fights back (a tank): the battle updates its combat and
    shots, and draws its turret. Checked by what it has, not by its class."""

    bullets: list

    def update_combat(self, ctx: IGameContext) -> None: ...

    def draw_muzzle(self, surface, camera) -> None: ...


@lru_cache(maxsize=64)
def _has_combat_methods(enemy_type: type[Any]) -> bool:
    return callable(getattr(enemy_type, "update_combat", None)) and callable(
        getattr(enemy_type, "draw_muzzle", None)
    )


def is_armed(enemy: Any) -> TypeGuard[ArmedEnemy]:
    """`isinstance(enemy, ArmedEnemy)`, but fast: the battle asks it for every
    enemy in every tick and frame, and typing's protocol check costs about
    40% of a heavy frame. Same answer for a real enemy class: the methods are
    looked up once per class (bounded cache, one entry per enemy class), the
    `bullets` list on the instance each time. Methods set on one instance
    only don't count; give the class the method."""
    # mypy's lru_cache stub wants a Hashable, which it doesn't see in `type`.
    armed_class = _has_combat_methods(type(enemy))  # type: ignore[arg-type]
    return armed_class and hasattr(enemy, "bullets")
