"""The air strike's rules: unlocking it, upgrading its tracks and launching its
planes. The game's HUD and the balance bots both go through here."""

from collections.abc import Callable

from pygame.math import Vector2

from domain.air_strike import AirStrikeConfig
from domain.game_state import GameState
from gameplay.strike_route import formation_starts, tile_center
from gameplay.towers import PlaneTower


class AirStrikeControl:
    def __init__(
        self,
        game_state: GameState,
        config: AirStrikeConfig,
        towers: list,
        make_plane: Callable[[Vector2, int], PlaneTower],
        map_size: tuple[int, int],
    ) -> None:
        """make_plane(position, angle): a plane of the current Bombs level there.
        towers: the battle's tower list (shared by reference), which the planes
        of a strike join."""
        self._game_state = game_state
        self.config = config
        self._towers = towers
        self._make_plane = make_plane
        self._map_size = map_size
        game_state.top_plane_level = config.max_level("bombs")

    @property
    def state(self):
        return self._game_state.air_strike

    @property
    def money(self) -> int:
        return self._game_state.money

    def _pay(self, price: int) -> bool:
        if self._game_state.money < price:
            return False
        self._game_state.decrease_money(price)
        return True

    def unlock(self) -> bool:
        """Buys the skill, ready at once. False (nothing changes) if it is
        already bought or the money doesn't cover it."""
        if self.state.unlocked or self._game_state.money < self.config.price:
            return False
        self.state.unlocked = True  # before paying: the money listeners see it
        return self._pay(self.config.price)

    def next_price(self, track: str) -> int | None:
        """What the next level of `track` costs, or None at its top."""
        level = self.state.levels[track]
        if level >= self.config.max_level(track):
            return None
        return self.config.price_to_reach(track, level + 1)

    def upgrade(self, track: str) -> bool:
        price = self.next_price(track)
        if not self.state.unlocked or price is None or self._game_state.money < price:
            return False
        self.state.levels[track] += 1  # before paying, as in unlock()
        return self._pay(price)

    @property
    def formation(self) -> list[tuple[float, float]]:
        """Each plane's (side, back) offset at the Squadron level."""
        return self.config.formations[self.state.levels["squadron"] - 1]

    @property
    def plane_count(self) -> int:
        return len(self.formation)

    @property
    def cooldown_seconds(self) -> float:
        return self.config.cooldown_s[self.state.levels["cooldown"] - 1]

    @property
    def band_width(self) -> float:
        """The width the squadron's bombs cover: the outer lanes plus a blast
        radius on each side."""
        radius = self.config.radius[self.state.levels["bombs"] - 1]
        return 2 * (max(abs(side) for side, _ in self.formation) + radius)

    def launch(self, target: Vector2) -> list[PlaneTower]:
        """Sends the squadron along the aimed direction through the tile at
        `target` (world) and starts the cooldown. Empty (nothing changes) if it isn't ready."""
        if not self.state.is_ready:
            return []
        angle = self.state.angle
        aim = tile_center(target, self._map_size)
        # The first plane tells how long it is, which is how far out they start.
        probe = self._make_plane(aim, angle)
        starts = formation_starts(
            aim, angle, self.formation, self._map_size, probe.length / 2
        )
        planes = [probe] + [self._make_plane(start, angle) for start in starts[1:]]
        for plane, start in zip(planes, starts):
            plane.place(start)
        self._towers.extend(planes)
        self.state.start_cooldown(self.cooldown_seconds)
        return planes
