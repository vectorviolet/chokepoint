from dataclasses import dataclass, field
from typing import Callable, TYPE_CHECKING

from domain.air_strike import AirStrike
from util.constants import TICK_MS

if TYPE_CHECKING:
    from gameplay.area import Area
    from gameplay.combat.enemy import Enemy
    from gameplay.flight_line import FlightLine
    from gameplay.tilemap import Obstacle
    from gameplay.towers.base_tower import BaseTower


# Tower types (1-based, as in config/towers.yaml and the saves).
GUN_TYPE = 1  # rapid gun: twin barrels
MISSILE_TYPE = 2  # homing missile: its projectile trails a flame
CANNON_TYPE = 3  # heavy cannon: twin barrels at its last level
PLANE_TYPE = 4  # the air strike's plane; its level is the skill's Bombs track
GROUND_TOWER_TYPES = (GUN_TYPE, MISSILE_TYPE, CANNON_TYPE)
# Ground towers whose shot is an instant muzzle flash, not a flying missile.
MUZZLE_FLASH_TYPES = (GUN_TYPE, CANNON_TYPE)


@dataclass
class WaveDef:
    """Composition + spawn timing for a single wave.

    `spawn_interval_ms` is `None` when the wave defers to WaveManager's default.
    """

    groups: list[tuple[int, int]]  # [(enemy_type, count), ...]
    spawn_interval_ms: int | None = None


@dataclass(frozen=True)
class PlaneWaves:
    """The enemy planes that join the waves (`planes` in config/waves.yaml)."""

    enemy_type: int
    first_wave: int
    count: int  # in the first wave
    one_more_every: int  # waves
    after: float  # the share of a wave's other enemies that come before them
    min_line: float  # world px: the shortest line across the map a run can draw

    def count_in(self, wave: int) -> int:
        if wave < self.first_wave:
            return 0
        return self.count + (wave - self.first_wave) // self.one_more_every

    def add_to(self, queue: list[int], wave: int) -> list[int]:
        """`queue` (enemy types in spawn order) with the planes of `wave`, spread
        evenly over its part past `after`."""
        planes = self.count_in(wave)
        start = int(len(queue) * self.after)
        rest = len(queue) - start
        out = queue[:start]
        done = start
        for i in range(1, planes + 1):
            at = start + i * rest // (planes + 1)
            out += [*queue[done:at], self.enemy_type]
            done = at
        return out + queue[done:]


@dataclass
class TowerConfig:
    """All per-type, per-level tower data.

    prices[type-1][level-1] is the buy/upgrade cost to *reach* that level
    (same index scheme used by the original code throughout). For planes,
    (built from config/skills.yaml) prices[3] is the unlock price, then the
    Bombs track's.
    """

    prices: list[list[int]]
    max_levels: list[int]
    ranges: list[list[int]]
    damages: list[list[int]]
    speeds: list[list[int]]
    hps: list[list[int] | None]  # None = invulnerable (e.g. planes)
    shoot_sounds: list[str | None]  # asset key per tower type; None = silent
    # Blind spot radius per level: enemies at this distance or closer can't
    # be targeted. 0 = none (every tower but the heavy cannon).
    min_ranges: list[list[int]] = field(default_factory=list)
    # How fast each ground tower's turret turns, in degrees per second.
    turn_rates: list[int] = field(default_factory=list)
    # The share of each type's damage that an enemy plane takes; 0 = it can't
    # target planes, or its bombs don't hit them (the air strike).
    air_shares: list[float] = field(default_factory=list)

    # The lookups below take the 1-based tower type and level the rest of the
    # game uses, and do the `- 1` for the lists above.

    def buy_price(self, tower_type: int) -> int:
        """The cost of a new tower of `tower_type` (its level-1 price)."""
        return self.prices[tower_type - 1][0]

    def price_at(self, tower_type: int, level: int) -> int:
        """The cost to reach `level` of `tower_type`."""
        return self.prices[tower_type - 1][level - 1]

    def spent_at(self, tower_type: int, level: int) -> int:
        """Everything paid for a tower at `level`: the purchase plus its upgrades."""
        return sum(self.prices[tower_type - 1][:level])

    def max_level(self, tower_type: int) -> int:
        return self.max_levels[tower_type - 1]

    def range_at(self, tower_type: int, level: int) -> int:
        return self.ranges[tower_type - 1][level - 1]

    def min_range_at(self, tower_type: int, level: int) -> int:
        """The blind spot's radius at `level`, or 0 if this config has none for
        that tower (a TowerConfig built without min_ranges)."""
        if tower_type - 1 < len(self.min_ranges):
            return self.min_ranges[tower_type - 1][level - 1]
        return 0

    def turn_rate(self, tower_type: int) -> int:
        return self.turn_rates[tower_type - 1]

    def air_share(self, tower_type: int) -> float:
        return self.air_shares[tower_type - 1]

    def damage_at(self, tower_type: int, level: int) -> int:
        return self.damages[tower_type - 1][level - 1]

    def speed_at(self, tower_type: int, level: int) -> int:
        return self.speeds[tower_type - 1][level - 1]

    def hp_at(self, tower_type: int, level: int) -> int | None:
        """Max HP at `level`; None for a tower that can't be hurt (the plane)."""
        hps = self.hps[tower_type - 1]
        return None if hps is None else hps[level - 1]

    def shoot_sound(self, tower_type: int) -> str | None:
        return self.shoot_sounds[tower_type - 1]


@dataclass(frozen=True)
class ObstacleKind:
    """What a clearable obstacle is (config/obstacles.yaml): `name` is also its
    language key (`obstacle.<name>`), `price` what clearing it costs."""

    name: str
    price: int


class GameState:
    """Pure game state — no pygame, no rendering, no game-object lists."""

    def __init__(self, start_money: int, start_lives: int) -> None:
        self.money: int = start_money
        self.lives: int = start_lives
        self.level: int = 1
        self.speed: int = 1
        self.is_started: bool = False
        self.selected_tower: "BaseTower | None" = None
        # The enemy clicked for its HP numbers; never saved. At most one of
        # selected_tower / selected_enemy / selected_obstacle / selected_area is
        # set at a time.
        self.selected_enemy: "Enemy | None" = None
        # The map obstacle clicked, for its Clear panel; never saved.
        self.selected_obstacle: "Obstacle | None" = None
        # The tiles selected by a drag, or the whole map (Ctrl+A); never saved.
        self.selected_area: "Area | None" = None
        self.air_strike = AirStrike()
        # The line this run's enemy planes fly; None only before a run is entered.
        # The game draws it after reset(), or restores it.
        self.flight_line: "FlightLine | None" = None
        # The Bombs track's top level (config/skills.yaml); the game sets it, for
        # the legacy `plane_level` of save files.
        self.top_plane_level: int = 4
        self.has_won: bool = False
        # Game time in ms: advances one TICK_MS * speed per tick while the
        # game runs, and stands still while it's paused. Every gameplay
        # timer (spawn intervals, reloads, fuses, ...) reads this rather
        # than the wall clock, so pausing freezes them and x2/x4 speed
        # runs them faster along with movement.
        self.time_ms: float = 0.0

        self._money_cbs: list[Callable[[int], None]] = []
        self._lives_cbs: list[Callable[[int], None]] = []
        self._level_cbs: list[Callable[[int], None]] = []
        self._spend_cbs: list[Callable[[int], None]] = []

    def reset(self, money: int, lives: int) -> None:
        """A new run: the starting `money` and `lives`, round 1 at speed x1,
        stopped, the air strike locked, not won, nothing selected. Game time and
        the listeners stay."""
        self.money = money
        self.lives = lives
        self.level = 1
        self.speed = 1
        self.is_started = False
        self.air_strike.reset()
        self.flight_line = None
        self.has_won = False
        self.selected_tower = None
        self.selected_enemy = None
        self.selected_obstacle = None
        self.selected_area = None

    def to_save(self) -> dict:
        """The part of the run a save file keeps (the `game_state` entry)."""
        return {
            "money": self.money,
            "lives": self.lives,
            "level": self.level,
            "speed": self.speed,
            "is_started": self.is_started,
            # What releases with the one-time plane upgrade read; the levels
            # themselves are the save's `air_strike` entry.
            "plane_level": 2 if self.plane_level >= self.top_plane_level else 1,
            "has_won": self.has_won,
        }

    def restore(self, saved: dict) -> None:
        """Loads a `to_save()` dict. A key an older save lacks keeps the current
        money, lives, level and speed, or takes the new-run value (not started,
        not won). The air strike and the planes' line are restored by the save code. Nothing stays
        selected."""
        self.money = saved.get("money", self.money)
        self.lives = saved.get("lives", self.lives)
        self.level = saved.get("level", self.level)
        self.speed = saved.get("speed", self.speed)
        self.is_started = saved.get("is_started", False)
        self.has_won = saved.get("has_won", False)
        self.selected_tower = None
        self.selected_enemy = None
        self.selected_obstacle = None
        self.selected_area = None

    @property
    def plane_level(self) -> int:
        """The level every plane flies at: the air strike's Bombs level."""
        return self.air_strike.levels["bombs"]

    @plane_level.setter
    def plane_level(self, level: int) -> None:
        self.air_strike.levels["bombs"] = level

    # ── listeners ────────────────────────────────────────────────────────────

    def add_money_listener(self, cb: Callable[[int], None]) -> None:
        self._money_cbs.append(cb)

    def add_lives_listener(self, cb: Callable[[int], None]) -> None:
        self._lives_cbs.append(cb)

    def add_spend_listener(self, cb: Callable[[int], None]) -> None:
        """`cb(amount)` is called for every spend (`decrease_money`: a tower
        bought, a tower or the air strike paid for), after the money listeners."""
        self._spend_cbs.append(cb)

    def add_level_listener(self, cb: Callable[[int], None]) -> None:
        self._level_cbs.append(cb)

    # ── mutations ─────────────────────────────────────────────────────────────

    def increase_money(self, amount: int) -> None:
        self.money += amount
        for cb in self._money_cbs:
            cb(self.money)

    def decrease_money(self, amount: int) -> None:
        """Spends `amount` (the only way coins are spent: buying and upgrading)."""
        self.money -= amount
        for cb in self._money_cbs:
            cb(self.money)
        for cb in self._spend_cbs:
            cb(amount)

    def decrease_lives(self, amount: int) -> None:
        self.lives = max(0, self.lives - amount)
        for cb in self._lives_cbs:
            cb(self.lives)

    def tick(self) -> None:
        if self.is_started:
            self.time_ms += TICK_MS * self.speed
            self.air_strike.tick(TICK_MS * self.speed)

    def advance_level(self) -> None:
        self.level += 1
        for cb in self._level_cbs:
            cb(self.level)
