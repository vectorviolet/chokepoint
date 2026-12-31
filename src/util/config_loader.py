import functools
from dataclasses import dataclass
from pathlib import Path

import yaml

from domain.air_strike import TRACKS, AirStrikeConfig
from domain.game_state import ObstacleKind, TowerConfig, WaveDef
from util.paths import resource_path

# Anchored to the resource root (not this file) so it resolves inside a
# PyInstaller bundle, where module files are relocated but bundled data is not.
_CONFIG_DIR = resource_path("config")
# One <code>.yaml per language (pygamine localization).
LANG_DIR = _CONFIG_DIR / "lang"


@dataclass
class EnemyStats:
    hp: int
    speed: float
    kill_money: int
    damage: int
    range: int | None = None  # tanks only
    fire_interval_ms: int | None = None  # tanks only
    bullet_damage: int | None = None  # tanks only


def load_settings() -> dict:
    """config/settings.yaml as parsed YAML (window, gameplay, camera, audio)."""
    with open(_CONFIG_DIR / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


# Used when settings.yaml has no `hud` section (or a key of it).
HUD_DEFAULTS = {"money_style": "count_up", "money_roll_ms": 200}


def gameplay_settings(settings: dict | None = None) -> dict:
    """The `gameplay` section of settings.yaml (starting money and lives,
    the default toggles), read from `settings` or loaded when not given."""
    return (load_settings() if settings is None else settings)["gameplay"]


def hud_settings(settings: dict | None = None) -> dict:
    """The `hud` section of settings.yaml (`money_style`: how the money number
    follows the kill coins; `money_roll_ms`: the odometer's roll, in ms). A missing
    section or key takes its default; the roll must be a positive whole number
    (both styles check it, so a bad value fails at startup)."""
    loaded = load_settings() if settings is None else settings
    hud = {**HUD_DEFAULTS, **(loaded.get("hud") or {})}
    roll = hud["money_roll_ms"]
    if type(roll) is not int or roll < 1:
        raise ValueError(
            f"hud.money_roll_ms must be a whole number of at least 1, got {roll!r}"
        )
    return hud


def itch_page_url(settings: dict | None = None) -> str:
    """The game's itch.io page (`links.itch_page` in settings.yaml), which the
    web build's Thanks screen opens."""
    return (load_settings() if settings is None else settings)["links"]["itch_page"]


def parse_hp(hp, where: str) -> int:
    """One HP value from a config file. The HP bars divide by it, so it must
    be a whole number of at least 1; raises ValueError naming `where` if
    not (so a bad config fails at startup, not when a bar is drawn)."""
    if type(hp) is not int or hp < 1:
        raise ValueError(
            f"{where}: hp must be a whole number of at least 1, got {hp!r}"
        )
    return hp


def parse_hps(tower: dict) -> list[int] | None:
    """A tower's per-level `hps`, or None when it has none (planes). Raises
    ValueError naming the tower type unless every level is a valid HP."""
    hps = tower.get("hps")
    if hps is None:
        return None
    where = f"config/towers.yaml: tower type {tower['type']}"
    if not isinstance(hps, list):
        raise ValueError(f"{where}: hps must be a list, got {hps!r}")
    return [parse_hp(hp, where) for hp in hps]


def load_air_strike_config() -> AirStrikeConfig:
    """config/skills.yaml's air strike, read once a process: every plane asks
    for it, and reading it takes milliseconds. Shared, so don't change its
    lists (take a copy with dataclasses.replace). Raises ValueError unless
    every list has one entry per level of its track."""
    return _read_air_strike_config(_CONFIG_DIR / "skills.yaml")


@functools.cache
def _read_air_strike_config(path: Path) -> AirStrikeConfig:
    with open(path) as f:
        data = yaml.safe_load(f)["air_strike"]
    bombs, squadron, cooldown = (data[track] for track in TRACKS)
    config = AirStrikeConfig(
        price=data["price"],
        plane_speed=data["plane_speed"],
        prices={track: list(data[track]["prices"]) for track in TRACKS},
        radius=bombs["radius"],
        damage=bombs["damage"],
        sprites=bombs["sprites"],
        scales=bombs["scales"],
        formations=[
            [(side, back) for side, back in formation]
            for formation in squadron["formations"]
        ],
        cooldown_s=cooldown["seconds"],
    )
    per_level = {
        "bombs": (config.radius, config.damage, config.sprites, config.scales),
        "squadron": (config.formations,),
        "cooldown": (config.cooldown_s,),
    }
    for track, lists in per_level.items():
        if any(len(values) != config.max_level(track) for values in lists):
            raise ValueError(
                f"config/skills.yaml: every list of {track} needs one entry per "
                "level (one more than its prices)"
            )
    if not all(config.formations):
        raise ValueError("config/skills.yaml: a squadron formation has no planes")
    return config


def load_tower_config() -> TowerConfig:
    """The three ground towers of config/towers.yaml, and the air strike's
    planes (PLANE_TYPE), their levels being its Bombs track."""
    with open(_CONFIG_DIR / "towers.yaml") as f:
        data = yaml.safe_load(f)

    towers = sorted(data["towers"], key=lambda t: t["type"])
    strike = load_air_strike_config()
    levels = strike.max_level("bombs")
    return TowerConfig(
        prices=[t["prices"] for t in towers]
        + [[strike.price, *strike.prices["bombs"]]],
        max_levels=[t["max_level"] for t in towers] + [levels],
        # Copies: the air strike's config is shared.
        ranges=[t["ranges"] for t in towers] + [list(strike.radius)],
        damages=[t["damages"] for t in towers] + [list(strike.damage)],
        speeds=[t["speeds"] for t in towers] + [[strike.plane_speed] * levels],
        hps=[parse_hps(t) for t in towers] + [None],
        shoot_sounds=[t.get("shoot_sound") for t in towers] + [None],
        min_ranges=[parse_min_ranges(t) for t in towers] + [[0] * levels],
        turn_rates=[parse_turn_rate(t) for t in towers],
    )


def parse_turn_rate(tower: dict) -> int:
    """A tower's `turn_rate`, a whole number of degrees per second above 0."""
    rate = tower.get("turn_rate")
    if not isinstance(rate, int) or isinstance(rate, bool) or rate <= 0:
        raise ValueError(
            f"config/towers.yaml: tower {tower.get('type')} needs a turn_rate "
            f"above 0 (degrees per second), got {rate!r}"
        )
    return rate


def parse_min_ranges(tower: dict) -> list[int]:
    """A tower's per-level `min_ranges` (its blind spot), or 0 at every
    level when it has none. Raises ValueError naming the tower type unless
    there's one per level, each at least 0 and below that level's range."""
    ranges = tower["ranges"]
    min_ranges = tower.get("min_ranges")
    if min_ranges is None:
        return [0] * len(ranges)
    where = f"config/towers.yaml: tower type {tower['type']}"
    if not isinstance(min_ranges, list) or len(min_ranges) != len(ranges):
        raise ValueError(f"{where} needs one min_ranges entry per level")
    for min_range, max_range in zip(min_ranges, ranges):
        if type(min_range) is not int or not 0 <= min_range < max_range:
            raise ValueError(
                f"{where}: min_ranges must be whole numbers from 0 up to "
                f"(not including) the range, got {min_range} for {max_range}"
            )
    return list(min_ranges)


@dataclass(frozen=True)
class TowerTooltip:
    """A tower's name and one line each for what it's good and bad at (the
    buy button's hover tooltip). They live in the language files
    (`tower_<type>` in config/lang/<code>.yaml), so the game shows them in the
    current language; this reads one language's file, for the stats pages."""

    name: str
    strength: str
    weakness: str


def tower_types() -> list[int]:
    """The tower types of config/towers.yaml, in order (the buy buttons' order)."""
    with open(_CONFIG_DIR / "towers.yaml") as f:
        return sorted(t["type"] for t in yaml.safe_load(f)["towers"])


def parse_tower_tooltips(
    data: dict, types: list[int] | None = None
) -> dict[int, TowerTooltip]:
    """Tooltips keyed by tower type, from a parsed language file, for each of
    `types` (default: every tower in towers.yaml). Raises ValueError naming
    the tower type if a name or line is missing or blank."""
    tooltips = {}
    for tower_type in tower_types() if types is None else types:
        tower = data.get(f"tower_{tower_type}") or {}
        for key in ("name", "strength", "weakness"):
            text = tower.get(key)
            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"language file: tower_{tower_type} needs a non-empty {key}"
                )
        tooltips[tower_type] = TowerTooltip(
            **{k: tower[k].strip() for k in ("name", "strength", "weakness")}
        )
    return tooltips


def load_tower_tooltips(language: str = "en") -> dict[int, TowerTooltip]:
    with open(LANG_DIR / f"{language}.yaml", encoding="utf-8") as f:
        return parse_tower_tooltips(yaml.safe_load(f))


def load_obstacle_kinds() -> dict[int, ObstacleKind]:
    """config/obstacles.yaml as tileset gid -> the kind of obstacle it pictures.
    Raises ValueError for a price that isn't a positive whole number or a gid
    listed twice."""
    with open(_CONFIG_DIR / "obstacles.yaml") as f:
        data = yaml.safe_load(f)
    kinds: dict[int, ObstacleKind] = {}
    for name, entry in data["kinds"].items():
        price = entry["price"]
        if type(price) is not int or price <= 0:
            raise ValueError(f"config/obstacles.yaml: {name}: bad price {price!r}")
        kind = ObstacleKind(name, price)
        for gid in entry["tiles"]:
            if gid in kinds:
                raise ValueError(f"config/obstacles.yaml: tile {gid} listed twice")
            kinds[gid] = kind
    return kinds


def load_enemy_stats() -> dict[int, EnemyStats]:
    with open(_CONFIG_DIR / "enemies.yaml") as f:
        data = yaml.safe_load(f)

    return {
        int(k): EnemyStats(
            hp=parse_hp(v["hp"], f"config/enemies.yaml: enemy type {k}"),
            speed=float(v["speed"]),
            kill_money=v["kill_money"],
            damage=v["damage"],
            range=v.get("range"),
            fire_interval_ms=v.get("fire_interval_ms"),
            bullet_damage=v.get("bullet_damage"),
        )
        for k, v in data["enemies"].items()
    }


def load_wave_compositions() -> dict[int, WaveDef]:
    """Parse waves.yaml.

    Each wave entry may be either:
      - a list of {type, count} groups (default spawn interval), or
      - a dict {spawn_interval: <ms>, groups: [{type, count}, ...]}.
    """
    with open(_CONFIG_DIR / "waves.yaml") as f:
        data = yaml.safe_load(f)

    waves: dict[int, WaveDef] = {}
    for wave, entry in data["waves"].items():
        if isinstance(entry, list):
            groups, interval = entry, None
        else:
            groups, interval = entry["groups"], entry.get("spawn_interval")
        waves[int(wave)] = WaveDef(
            groups=[(e["type"], e["count"]) for e in groups],
            spawn_interval_ms=interval,
        )
    return waves
