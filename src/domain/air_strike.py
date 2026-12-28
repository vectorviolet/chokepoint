"""The air strike skill's run state and its config (config/skills.yaml). Pure:
no pygame, no game objects. The planes are flown by gameplay.air_strike."""

import logging
import math
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# The upgrade tracks, in the upgrade panel's order.
TRACKS = ("bombs", "squadron", "cooldown")
# The wheel turns the route by this many degrees a notch.
ANGLE_STEP_DEG = 15


@dataclass(frozen=True)
class AirStrikeConfig:
    """`prices[track]` is what reaching level 2, 3, ... of a track costs; every
    other list has one entry per level of its track. A formation is each
    plane's (side, back) offset in world px, the leading plane's first."""

    price: int
    plane_speed: int
    prices: dict[str, list[int]]
    radius: list[int]
    damage: list[int]
    sprites: list[int]
    scales: list[float]
    formations: list[list[tuple[float, float]]]
    cooldown_s: list[float]

    @property
    def planes(self) -> list[int]:
        """The number of planes at each Squadron level."""
        return [len(formation) for formation in self.formations]

    def max_level(self, track: str) -> int:
        return len(self.prices[track]) + 1

    def price_to_reach(self, track: str, level: int) -> int:
        return self.prices[track][level - 2]


class AirStrike:
    """What a run knows of the skill: whether it is unlocked, the three levels,
    the cooldown left, the direction last aimed, and the kills and money its
    bombs earned."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.unlocked = False
        self.levels = dict.fromkeys(TRACKS, 1)
        self.cooldown_left_ms = 0.0
        # The full cooldown of the last launch, for the button's sweep.
        self.cooldown_total_ms = 0.0
        self.angle = 0  # degrees, clockwise on screen; 0 flies right
        self.kills = 0
        self.money_earned = 0

    @property
    def is_ready(self) -> bool:
        return self.unlocked and self.cooldown_left_ms <= 0

    def tick(self, game_ms: float) -> None:
        if self.cooldown_left_ms > 0:
            self.cooldown_left_ms = max(0.0, self.cooldown_left_ms - game_ms)

    def start_cooldown(self, seconds: float) -> None:
        self.cooldown_left_ms = self.cooldown_total_ms = seconds * 1000.0

    def turn(self, steps: int) -> None:
        self.angle = (self.angle + steps * ANGLE_STEP_DEG) % 360

    def record_kill(self, money: int) -> None:
        self.kills += 1
        self.money_earned += money

    # ── saves ────────────────────────────────────────────────────────────────

    def to_save(self) -> dict | None:
        """The save's `air_strike` entry, or None for a run that has nothing of
        the skill's to keep (the key is then left out)."""
        if not (self.unlocked or self.angle or self.kills or self.money_earned):
            return None
        return {
            "unlocked": self.unlocked,
            **self.levels,
            "cooldown_left_ms": self.cooldown_left_ms,
            "cooldown_total_ms": self.cooldown_total_ms,
            "angle": self.angle,
            "kills": self.kills,
            "money_earned": self.money_earned,
        }

    def restore(self, saved: object, config: AirStrikeConfig) -> None:
        """Loads a `to_save()` dict (None: a save without one, a new run's
        state). A broken value takes its default, with a warning."""
        self.reset()
        if saved is None:
            return
        if not isinstance(saved, dict):
            logger.warning("Ignored a broken air_strike entry: %r", saved)
            return
        self.unlocked = _saved(saved, "unlocked", False, lambda v: type(v) is bool)
        for track in TRACKS:
            top = config.max_level(track)
            self.levels[track] = _saved(
                saved, track, 1, lambda v: type(v) is int and 1 <= v <= top
            )
        for key in ("cooldown_left_ms", "cooldown_total_ms"):
            setattr(self, key, float(_saved(saved, key, 0.0, _is_duration)))
        self.angle = _saved(saved, "angle", 0, is_angle) % 360
        for key in ("kills", "money_earned"):
            setattr(
                self,
                key,
                _saved(saved, key, 0, lambda v: type(v) is int and v >= 0),
            )


def _is_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _is_duration(value) -> bool:
    return _is_number(value) and 0 <= value <= 1e7


def is_angle(value) -> bool:
    return _is_number(value) and abs(value) <= 1e7


def _saved(saved: dict, key: str, default, valid):
    value = saved.get(key, default)
    if valid(value):
        return value
    logger.warning("Ignored a broken saved air strike value: %s=%r", key, value)
    return default
