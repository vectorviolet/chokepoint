"""Strategy bots for scripts/balance_sim.py (issue #70).

A bot is a list of steps: an opener played once, then a cycle repeated for
the rest of the run. A bot may switch to another cycle from a given wave
on (`phases`); the new cycle starts from its first step. Each step is one
purchase, and the bot plays them strictly in order: when it can't afford
the next step it waits (saving up) rather than skipping ahead. A step that
can't apply at all (an upgrade with no tower left to upgrade, a placement
with no free tile, UPG PLANES already bought) is skipped.

The steps:

    Place(t, ring)   a new tower of type t on the free build tile of `ring`
                     that covers the most path (see rank_tiles()): "front"
                     is the row of tiles right beside the path, "back" the
                     row behind it. With the ring full, any free tile.
                     "random" is any tile whose range reaches the path, in
                     an order drawn from the seed, not by coverage. "air" is
                     the tiles that cover the most of the enemy planes' line
                     (missile launchers only).
    Upgrade(t)       the lowest-level standing tower of type t below its
                     max level (the first bought on a tie) goes up a level.
    UnlockStrike()   buys the air strike; the bot then fires it by itself
                     along the best line whenever it is ready and enough
                     enemies are there (see balance_strike.py).
    UpgradeStrike(k) the next level of the strike's track k.

Every purchase goes through the game's own rules and money (see
balance_sim.Sim): placement through TowerPlacementController, upgrades
through the tower's own upgrade button.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from pygame.math import Vector2

GUN, MISSILE, CANNON, PLANE = 1, 2, 3, 4
TOWER_NAMES = {GUN: "gun", MISSILE: "missile", CANNON: "cannon", PLANE: "plane"}

# Build-tile rings, as distances (in tiles) from the tile center to the path.
RINGS = {"front": (0.5, 1.6), "back": (1.6, 3.0)}
# Path sample spacing (world px) used to measure how much path a spot covers.
SAMPLE_PX = 8

# Step results.
DONE, WAIT, SKIP = "done", "wait", "skip"


@dataclass(frozen=True)
class Place:
    tower_type: int
    ring: str = "front"


@dataclass(frozen=True)
class Upgrade:
    tower_type: int


@dataclass(frozen=True)
class UnlockStrike:
    """Buys the air strike. Once bought, the bot aims and fires it by itself
    whenever it is ready (balance_sim.Sim.use_strike)."""


@dataclass(frozen=True)
class UpgradeStrike:
    track: str  # domain.air_strike.TRACKS


class Bot:
    """Plays its opener once, then the cycle of the current phase, one
    affordable step at a time."""

    name = ""
    description = ""
    opener: tuple = ()
    # ((from_wave, cycle), ...) in wave order; the first from wave 1.
    phases: tuple = ()

    def __init__(self) -> None:
        self._index = 0  # steps played (or skipped) so far
        self._phase = 0
        self._phase_start = 0  # self._index when the current phase began

    def _next_step(self):
        if self._index < len(self.opener):
            return self.opener[self._index]
        cycle = self.phases[self._phase][1]
        start = max(self._phase_start, len(self.opener))
        return cycle[(self._index - start) % len(cycle)]

    def _enter_phase(self, level: int) -> None:
        phase = self._phase
        while phase + 1 < len(self.phases) and self.phases[phase + 1][0] <= level:
            phase += 1
        if phase != self._phase:
            self._phase, self._phase_start = phase, self._index

    def act(self, sim) -> None:
        """Buys as many steps, in order, as the money allows right now."""
        self._enter_phase(sim.gs.level)
        skipped = 0
        longest = len(self.opener) + max(len(c) for _, c in self.phases)
        while skipped <= longest:  # stop when every step is skipped
            result = sim.apply(self._next_step())
            if result == WAIT:
                return
            self._index += 1
            skipped = skipped + 1 if result == SKIP else 0

    def wave_ended(self, lives_lost: int) -> None:
        """Called after each wave with the lives it cost."""


# The strike is unlocked from this wave: it costs 600, and the early waves pay
# far too little to fund it alongside the first towers.
STRIKE_FROM_WAVE = 10
# Its levels are bought from this wave: before it, saving up for one of them
# costs more towers than it is worth.
STRIKE_LEVELS_FROM_WAVE = 18

# The early waves pay little (wave 1: 24 money in all), and rapid guns are
# the cheapest damage, so every build except gun_spam (all guns anyway) and
# minimal opens with this many guns before its own plan.
OPENING_GUNS = 6
GUN_OPENER = (Place(GUN),) * OPENING_GUNS


class GunSpam(Bot):
    name = "gun_spam"
    description = "rapid guns only, on the best tiles on both sides of the path"
    phases = ((1, (Place(GUN),)),)


GUN_CANNON_CYCLE = (Place(GUN), Place(GUN), Place(CANNON, "back"), Upgrade(CANNON))


class GunCannon(Bot):
    name = "gun_cannon"
    description = (
        "6 rapid guns, then a front line of guns with heavy cannons in the "
        "row behind (2 guns per cannon), cannons upgraded"
    )
    opener = GUN_OPENER
    phases = ((1, GUN_CANNON_CYCLE),)


class Missile(Bot):
    name = "missile"
    description = (
        "6 rapid guns, then homing missiles only, each upgraded to level 3 "
        "before the next"
    )
    opener = GUN_OPENER
    phases = ((1, (Place(MISSILE), Upgrade(MISSILE), Upgrade(MISSILE))),)


def strike_levels(cycle: tuple) -> tuple:
    """`cycle` with one level of the air strike after each round of it."""
    return (
        cycle
        + (UpgradeStrike("squadron"),)
        + cycle
        + (UpgradeStrike("bombs"),)
        + cycle
        + (UpgradeStrike("cooldown"),)
    )


class StrikeGuns(Bot):
    name = "air_strike"
    description = (
        "rapid guns as gun_spam, plus the air strike from wave 10 and from "
        "wave 18 a Squadron, Bombs or Cooldown level after every 6 guns"
    )
    opener = GUN_OPENER
    phases = (
        (1, (Place(GUN),)),
        (STRIKE_FROM_WAVE, (UnlockStrike(),) + GUN_OPENER),
        (STRIKE_LEVELS_FROM_WAVE, strike_levels(GUN_OPENER)),
    )


MIXED_CYCLE = (
    Place(GUN),
    Place(MISSILE),
    Place(CANNON, "back"),
    Upgrade(MISSILE),
    Upgrade(CANNON),
    Upgrade(MISSILE),
    Place(GUN),
)


class Mixed(Bot):
    name = "mixed"
    description = (
        "6 rapid guns, then all three ground towers with upgrades (gun, "
        "missile, cannon behind, upgrades), plus the air strike from wave 10 "
        "and from wave 18 one of its levels after each cycle"
    )
    opener = GUN_OPENER
    phases = (
        (1, MIXED_CYCLE),
        (STRIKE_FROM_WAVE, (UnlockStrike(),) + MIXED_CYCLE),
        (STRIKE_LEVELS_FROM_WAVE, strike_levels(MIXED_CYCLE)),
    )


# From the wave whose start shows the enemy planes' line, the bots below that
# defend against planes build launchers along it.
AIR_FROM_WAVE = 15
AIR_DEFENSE = (Place(MISSILE, "air"), Upgrade(MISSILE), Upgrade(MISSILE))
CANNON_CYCLE = (Place(CANNON, "back"), Upgrade(CANNON))


class Cannons(Bot):
    name = "cannons"
    description = (
        "6 rapid guns, then heavy cannons only, each upgraded: nothing but the "
        "guns can hit planes"
    )
    opener = GUN_OPENER
    phases = ((1, CANNON_CYCLE),)


class CannonsAir(Bot):
    name = "cannons_aa"
    description = (
        "as cannons, plus missile launchers at level 3 beside the enemy planes' "
        "line: two in wave 15, then one after every 3 cannons"
    )
    opener = GUN_OPENER
    phases = (
        (1, CANNON_CYCLE),
        (AIR_FROM_WAVE, AIR_DEFENSE * 2 + CANNON_CYCLE * 3 + AIR_DEFENSE),
        (AIR_FROM_WAVE + 2, CANNON_CYCLE * 3 + AIR_DEFENSE),
    )


class MixedAir(Bot):
    name = "mixed_aa"
    description = (
        "as mixed, plus missile launchers at level 3 beside the enemy planes' "
        "line: two in wave 15, then one after each cycle"
    )
    opener = GUN_OPENER
    phases = (
        (1, MIXED_CYCLE),
        (STRIKE_FROM_WAVE, (UnlockStrike(),) + MIXED_CYCLE),
        (AIR_FROM_WAVE, AIR_DEFENSE * 2 + MIXED_CYCLE),
        (STRIKE_LEVELS_FROM_WAVE, strike_levels(MIXED_CYCLE + AIR_DEFENSE)),
    )


AIR_BOTS = (Cannons, CannonsAir, MixedAir)


class Minimal(Bot):
    """The difficulty floor: it buys rapid guns (the cheapest tower) only
    while its defense has proved too weak -- from a lost life until a
    whole wave passes without one -- and saves otherwise. Towers destroyed
    by tanks are only replaced once that leaks."""

    name = "minimal"
    description = (
        "rapid guns only, bought only after a life is lost and until a wave "
        "passes without a leak"
    )
    phases = ((1, (Place(GUN),)),)

    def __init__(self) -> None:
        super().__init__()
        self._buying = True  # nothing built yet
        self._lives = None

    def act(self, sim) -> None:
        if self._lives is not None and sim.gs.lives < self._lives:
            self._buying = True
        self._lives = sim.gs.lives
        if self._buying:
            super().act(sim)

    def wave_ended(self, lives_lost: int) -> None:
        if lives_lost == 0:
            self._buying = False


# ── new players (#299) ───────────────────────────────────────────────────────
#
# Two mistakes a first run plausibly makes, alone and together. They model
# timing and placement only: like gun_spam these bots buy rapid guns, the
# cheapest damage, so each difference from gun_spam is that one mistake.
# (A new player who also saves up for the wrong tower does worse.) They were
# written before any number of the game was changed for #299: tune the game to
# them, never them to a goal.

# Game time (at x1, real time) from the start of a wave until the late builder
# has watched it come in, opened the buy bar and picked a tile.
LATE_BUILD_MS = 15_000


class NewLate(Bot):
    """Presses start with nothing built and spends once per wave,
    LATE_BUILD_MS after it began; money that comes in later waits for the
    next wave."""

    name = "new_late"
    description = (
        "a new player who builds late: rapid guns on the best tiles, bought "
        f"only once per wave, {LATE_BUILD_MS // 1000} seconds after it began "
        "(nothing stands when the first round starts)"
    )
    phases = ((1, (Place(GUN),)),)

    def __init__(self) -> None:
        super().__init__()
        self._level = 0
        self._build_at: float | None = None  # None: this wave's visit is done

    def act(self, sim) -> None:
        if sim.gs.level != self._level:
            self._level = sim.gs.level
            self._build_at = sim.gs.time_ms + LATE_BUILD_MS
        if self._build_at is not None and sim.gs.time_ms >= self._build_at:
            self._build_at = None
            super().act(sim)


class NewSpots(Bot):
    """Builds as promptly as gun_spam, but anywhere the range circle touches
    the path."""

    name = "new_spots"
    description = (
        "a new player who builds in poor spots: rapid guns as soon as the "
        "money allows, on random tiles whose range reaches the path at all"
    )
    phases = ((1, (Place(GUN, "random"),)),)


class NewBoth(NewLate):
    name = "new_both"
    description = (
        "a new player who makes both mistakes: random tiles as new_spots, "
        "bought as late as new_late"
    )
    phases = NewSpots.phases


NEW_PLAYERS = (NewLate, NewSpots, NewBoth)

STRATEGIES: dict[str, type[Bot]] = {
    bot.name: bot
    for bot in (
        GunSpam,
        GunCannon,
        Missile,
        StrikeGuns,
        Mixed,
        *AIR_BOTS,
        Minimal,
        *NEW_PLAYERS,
    )
}


# ── where to build ───────────────────────────────────────────────────────────


def path_samples(waypoints: list[Vector2], spacing: float = SAMPLE_PX) -> list:
    """Points every `spacing` px along the path polyline."""
    points = []
    for a, b in zip(waypoints, waypoints[1:]):
        length = a.distance_to(b)
        steps = max(1, int(length // spacing))
        points.extend(a.lerp(b, i / steps) for i in range(steps))
    points.append(Vector2(waypoints[-1]))
    return points


def rank_tiles(
    tilemap, tower_config, rng: random.Random, flight_line: list[Vector2]
) -> dict:
    """{(tower_type, ring): [(row, col), ...]} for the ground towers: the
    build tiles of each ring, best first. Best covers the most path within
    the tower's level-1 range and outside its blind spot; ties are broken
    by `rng` (the run's seed). Ring "any" is every build tile that reaches the
    path, "random" the same tiles in an order drawn from `rng`. (MISSILE, "air") is
    ranked by how much of the run's `flight_line` (its two ends) a tile covers."""
    from gameplay.path_geometry import distance_to_path
    from util.constants import HALF_TILE, TILE_SIZE

    samples = path_samples(tilemap.waypoints)
    tiles = []
    for row, cells in enumerate(tilemap.buildable_grid):
        for col, buildable in enumerate(cells):
            if buildable:
                center = Vector2(
                    col * TILE_SIZE + HALF_TILE, row * TILE_SIZE + HALF_TILE
                )
                tiles.append((row, col, center))
    rng.shuffle(tiles)  # the seeded tie-break; sorted() below is stable
    distance = {
        (row, col): distance_to_path(center, tilemap.waypoints) / TILE_SIZE
        for row, col, center in tiles
    }
    ranked = {}
    for tower_type in (GUN, MISSILE, CANNON):
        reach = tower_config.ranges[tower_type - 1][0] ** 2
        mins = tower_config.min_ranges
        blind = (mins[tower_type - 1][0] if tower_type <= len(mins) else 0) ** 2
        cover = {}
        for row, col, center in tiles:
            cover[(row, col)] = sum(
                1 for p in samples if blind < center.distance_squared_to(p) <= reach
            )
        by_cover = sorted(
            ((row, col) for row, col, _ in tiles if cover[(row, col)] > 0),
            key=lambda rc: -cover[rc],
        )
        for ring, (near, far) in RINGS.items():
            ranked[(tower_type, ring)] = [
                rc for rc in by_cover if near <= distance[rc] < far
            ]
        ranked[(tower_type, "any")] = by_cover
    # Last, so the draws above are the same with or without it.
    for tower_type in (GUN, MISSILE, CANNON):
        order = sorted(ranked[(tower_type, "any")])
        rng.shuffle(order)
        ranked[(tower_type, "random")] = order
    line = path_samples(flight_line)
    reach = tower_config.range_at(MISSILE, 1) ** 2
    air = {}
    for row, col, center in tiles:
        covered = sum(1 for p in line if center.distance_squared_to(p) <= reach)
        if covered:
            air[(row, col)] = covered
    ranked[(MISSILE, "air")] = sorted(air, key=lambda rc: (-air[rc], rc))
    return ranked
