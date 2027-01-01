"""Build the stats reference in docs/stats/ from the game's config (issue #82).

    uv run python scripts/gen_stats.py                 # rewrite docs/stats/
    uv run python scripts/gen_stats.py --check         # exit 1 if a page is out of date
    uv run python scripts/gen_stats.py --wiki <dir>    # write the wiki copies into <dir>

Every number comes from config/towers.yaml, config/enemies.yaml and
config/waves.yaml through util.config_loader, and the per-wave figures come
from the game's own code: enemy HP and kill money from Enemy._calculate_stats,
the endless waves after the last authored one from WaveManager._wave_for, so
the pages show what the game does, not a copy of its formulas.
tests/test_stats_docs.py runs the check in CI. .github/workflows/wiki.yml
mirrors the pages to the GitHub wiki with --wiki, which renames them
(README.md -> Stats.md, towers.md -> Stats-Towers.md, ...) and rewrites the
links between them.

The pictures (docs/stats/images/) come from the game's own asset keys in
config/assets.yaml (tower_N_lvlL, tower_N_platform, enemy_N), combined the
way the game draws them; --check compares them as decoded pixels, so another
zlib or libpng build can't make it fail. --wiki writes them into <dir>/images/.

Never edit docs/stats/ by hand: change the config and run this script.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "pygamine"))

import pygame  # noqa: E402
from pygame.math import Vector2  # noqa: E402

from domain.air_strike import AirStrikeConfig  # noqa: E402
from domain.game_state import TowerConfig, WaveDef  # noqa: E402
from gameplay.combat.enemy import Enemy  # noqa: E402
from gameplay.combat.tank import tank_weapon  # noqa: E402
from gameplay.combat.wave_manager import (  # noqa: E402
    PLANE_WAVES,
    TANK_TYPES,
    WaveManager,
)
from gameplay.towers import GROUND_TOWER_TYPES, PLANE_TYPE  # noqa: E402
from gameplay.towers.base_tower import (  # noqa: E402
    REPAIR_SHARE,
    SELL_REFUND,
    WRECK_SELL_REFUND,
)
from gameplay.towers.plane_tower import BOMB_DROP_INTERVAL_MS  # noqa: E402
from gameplay.towers.turret_picture import compose_turret, full_load  # noqa: E402
from pygamine import AssetManager  # noqa: E402
from util.config_loader import (  # noqa: E402
    EnemyStats,
    TowerTooltip,
    gameplay_settings,
    load_air_strike_config,
    load_enemy_stats,
    load_obstacle_kinds,
    load_tower_config,
    load_tower_tooltips,
    load_wave_compositions,
)
from util.constants import TICKS_PER_SECOND, TILE_SIZE, WIN_WAVE  # noqa: E402

OUT = ROOT / "docs" / "stats"
# Pictures sit in this folder next to the pages, on GitHub and in the wiki
# alike, so one relative link works in both. The prefix keeps the wiki's own
# images apart from the ones the workflow may delete.
IMAGES_DIR = "images"
IMAGE_PREFIX = "stats-"
REPO = "https://github.com/vectorviolet/chokepoint"
# Endless waves listed after the last authored one, as a sample of the pattern.
ENDLESS_SAMPLE = 10
# config/enemies.yaml has no names, only comments; these are the README's roles.
ENEMY_NAMES = {
    1: "Grunt",
    2: "Fast runner",
    3: "Bruiser",
    4: "Heavy",
    5: "Tank",
    6: "Siege tank",
    7: "Plane",
}

# Page file in docs/stats/ -> page name in the wiki.
PAGES = {
    "README.md": "Stats",
    "towers.md": "Stats-Towers",
    "enemies.md": "Stats-Enemies",
    "waves.md": "Stats-Waves",
}

Link = Callable[[str], str]


@dataclass(eq=False)
class Picture:
    """One generated image: its file name in IMAGES_DIR, what it shows (alt
    text) and how to draw it. The pixels are drawn on first use, so the text
    pages never decode a PNG."""

    file: str
    alt: str
    render: Callable[[], pygame.Surface]
    first_level: int = 1  # a tower's: the lowest level it shows
    last_level: int = 1  # and the highest

    @cached_property
    def surface(self) -> pygame.Surface:
        return self.render()

    def markdown(self) -> str:
        return f"![{self.alt}]({IMAGES_DIR}/{self.file})"


@dataclass(frozen=True)
class Config:
    """Everything the pages are built from, each file read once."""

    towers: TowerConfig
    tooltips: dict[int, TowerTooltip]
    enemies: dict[int, EnemyStats]
    waves: dict[int, WaveDef]
    tower_pictures: dict[int, list[Picture]]
    enemy_pictures: dict[int, Picture]
    start_money: int
    start_lives: int
    obstacle_prices: dict[str, int]
    strike: AirStrikeConfig

    @property
    def last_authored(self) -> int:
        return max(self.waves)


def load_config() -> Config:
    gameplay = gameplay_settings()
    towers = load_tower_config()
    enemies = load_enemy_stats()
    assets = AssetManager()
    assets.load_manifest(ROOT / "config" / "assets.yaml")
    return Config(
        towers=towers,
        tooltips=load_tower_tooltips(),
        enemies=enemies,
        waves=load_wave_compositions(),
        tower_pictures=tower_pictures(towers, assets, load_air_strike_config()),
        strike=load_air_strike_config(),
        enemy_pictures=enemy_pictures(enemies, assets),
        start_money=gameplay["starting_money"],
        start_lives=gameplay["starting_lives"],
        obstacle_prices={k.name: k.price for k in load_obstacle_kinds().values()},
    )


def docs_link(page: str) -> str:
    return page


def wiki_link(page: str) -> str:
    return PAGES[page]


# ── pictures ─────────────────────────────────────────────────────────────────


def load_sprite(assets: AssetManager, key: str) -> pygame.Surface:
    """The image of an assets.yaml key, as the game loads it (no display
    needed: decoding is the same without convert_alpha)."""
    return pygame.image.load(assets.image_path(key))


def compose(parts: list[pygame.Surface]) -> pygame.Surface:
    """`parts` drawn back to front, each centered on the same point, the way
    the game draws a tower's platform and turret (camera scale 1). The canvas is
    at least one tile."""
    width = max([TILE_SIZE, *(p.get_width() for p in parts)])
    height = max([TILE_SIZE, *(p.get_height() for p in parts)])
    canvas = pygame.Surface((width, height), pygame.SRCALPHA)
    for part in parts:
        canvas.blit(part, part.get_rect(center=canvas.get_rect().center))
    return canvas


def tower_pictures(
    config: TowerConfig, assets: AssetManager, strike: AirStrikeConfig
) -> dict[int, list[Picture]]:
    """Tower type -> its pictures, one per run of levels that share a sprite.
    A ground tower is its platform (`tower_N_platform`) under the turret
    (`tower_N_lvlL`), as GroundTower draws them; the plane is its sprite
    without the shadow (`tower_N_shadow_lvlL`) PlaneTower draws under it.
    Only the keys are resolved here; the pixels are drawn on first use."""
    pictures: dict[int, list[Picture]] = {}
    for tower_type, levels in enumerate(config.max_levels, start=1):
        assert tower_type in GROUND_TOWER_TYPES or tower_type == PLANE_TYPE, (
            f"unknown tower type {tower_type}"
        )
        # Loaded once per tower, whichever of its pictures is drawn first.
        platform = cache(
            lambda t=tower_type: load_sprite(assets, f"tower_{t}_platform")
        )
        runs: list[tuple[int, int, str]] = []  # first level, last level, key
        previous_path = None
        for level in range(1, levels + 1):
            # The strike's plane takes its sprite from its Bombs level.
            sprite = strike.sprites[level - 1] if tower_type == PLANE_TYPE else level
            key = f"tower_{tower_type}_lvl{sprite}"
            path = str(assets.image_path(key))
            if path == previous_path:
                runs[-1] = (runs[-1][0], level, runs[-1][2])
            else:
                runs.append((level, level, key))
            previous_path = path

        def draw(key: str, level: int, tower_type: int = tower_type, platform=platform):
            if tower_type in GROUND_TOWER_TYPES:
                # At rest the barrel is the sprite's own orientation: the
                # turret is drawn unrotated, a launcher with all its missiles.
                turret = compose_turret(
                    lambda key: load_sprite(assets, key),
                    tower_type,
                    level,
                    full_load(tower_type, level),
                )
                return compose([platform(), turret])
            return compose([load_sprite(assets, key)])

        pictures[tower_type] = [
            Picture(
                f"{IMAGE_PREFIX}tower-{tower_type}-level-{first}.png",
                f"Level {first}" if first == last else f"Levels {first}-{last}",
                lambda key=key, draw=draw, level=first: draw(key, level),
                first,
                last,
            )
            for first, last, key in runs
        ]
    return pictures


def enemy_pictures(
    stats: dict[int, EnemyStats], assets: AssetManager
) -> dict[int, Picture]:
    """Enemy type -> its sprite (`enemy_N`); a tank also gets its muzzle
    (`enemy_N_muzzle`) on top, unrotated, as Tank draws it before it aims."""

    def draw(enemy_type: int) -> pygame.Surface:
        parts = [load_sprite(assets, f"enemy_{enemy_type}")]
        if enemy_type in TANK_TYPES:
            parts.append(load_sprite(assets, f"enemy_{enemy_type}_muzzle"))
        return compose(parts)

    return {
        enemy_type: Picture(
            f"{IMAGE_PREFIX}enemy-{enemy_type}.png",
            enemy_name(enemy_type),
            lambda enemy_type=enemy_type: draw(enemy_type),
        )
        for enemy_type in stats
    }


def all_pictures(config: Config) -> dict[str, pygame.Surface]:
    """Every generated image by file name."""
    pictures = [p for ps in config.tower_pictures.values() for p in ps]
    pictures += config.enemy_pictures.values()
    return {p.file: p.surface for p in pictures}


def pixels(surface: pygame.Surface) -> bytes:
    """The decoded RGBA bytes of `surface`."""
    return pygame.image.tobytes(surface, "RGBA")


def same_picture(path: Path, surface: pygame.Surface) -> bool:
    """Whether the PNG at `path` decodes to the same size and pixels as
    `surface`. Never compares the PNG bytes, which differ between zlib and
    libpng builds."""
    try:
        on_disk = pygame.image.load(path)
    except (pygame.error, OSError):
        return False
    return on_disk.get_size() == surface.get_size() and pixels(on_disk) == pixels(
        surface
    )


def extra_images(out: Path, wanted: dict[str, pygame.Surface]) -> list[str]:
    """Generated-looking files (`IMAGE_PREFIX*.png`) in `out`/IMAGES_DIR that
    aren't among the `wanted` ones; any other file there is not ours."""
    folder = out / IMAGES_DIR
    found = folder.glob(f"{IMAGE_PREFIX}*.png")
    return sorted(p.name for p in found if p.name not in wanted)


def stale_images(out: Path, wanted: dict[str, pygame.Surface]) -> list[str]:
    """Images (as `images/<file>`) missing from `out`, differing from `wanted`
    in decoded size or pixels, or no longer generated."""
    stale = [
        f"{IMAGES_DIR}/{name}"
        for name, surface in wanted.items()
        if not same_picture(out / IMAGES_DIR / name, surface)
    ]
    return stale + [f"{IMAGES_DIR}/{n}" for n in extra_images(out, wanted)]


def write_images(
    out: Path, images: dict[str, pygame.Surface], prune: bool = False
) -> None:
    """Write `images` into `out`/IMAGES_DIR; `prune` also deletes the `*.png`
    files there that aren't among them. A file that already decodes to the
    same pixels is left alone, so a rerun changes nothing in git."""
    folder = out / IMAGES_DIR
    folder.mkdir(parents=True, exist_ok=True)
    if prune:
        for name in extra_images(out, images):
            (folder / name).unlink()
    for name, surface in images.items():
        if not same_picture(folder / name, surface):
            pygame.image.save(surface, folder / name)


# ── formatting ───────────────────────────────────────────────────────────────


def money(n: int) -> str:
    return f"${n:,}"


def num(x: float, places: int = 1) -> str:
    return f"{x:,.{places}f}"


def tiles(px: float) -> str:
    return f"{px:g} ({px / TILE_SIZE:g} tiles)"


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def enemy_name(enemy_type: int) -> str:
    return ENEMY_NAMES.get(enemy_type, f"Enemy {enemy_type}")


def header(title: str, link: Link | None) -> list[str]:
    """A page's title and generated-file note; `link` adds a link back to
    the index (None on the index itself)."""
    back = "" if link is None else f" [Back to the index]({link('README.md')})."
    return [
        f"# {title}",
        "",
        "<!-- Generated by scripts/gen_stats.py from config/*.yaml; "
        "don't edit by hand. -->",
        "",
        f"Generated from the game's config by [`scripts/gen_stats.py`]"
        f"({REPO}/blob/main/scripts/gen_stats.py); don't edit it by hand.{back}",
        "",
    ]


# ── what the game does ───────────────────────────────────────────────────────


def scaled_enemy(enemy_type: int, wave: int) -> tuple[int, int]:
    """(max HP, kill money) of an enemy spawned in `wave`, by the game's code."""
    enemy = Enemy.__new__(Enemy)
    enemy._calculate_stats(enemy_type, wave)
    return enemy.max_hp, enemy.kill_money


def all_waves(
    authored: dict[int, WaveDef], last: int
) -> dict[int, tuple[list[tuple[int, int]], int, bool]]:
    """Wave -> (groups, spawn interval in ms, authored?) for waves 1..last,
    as the wave manager builds them."""
    manager = WaveManager([Vector2()], None)
    waves = {}
    for wave in range(1, last + 1):
        wave_def = authored.get(wave) or manager._wave_for(wave)
        groups = list(wave_def.groups)
        if planes := PLANE_WAVES.count_in(wave):
            groups.append((PLANE_WAVES.enemy_type, planes))
        waves[wave] = (
            groups,
            manager._interval_of(wave_def),
            wave in authored,
        )
    return waves


# ── pages ────────────────────────────────────────────────────────────────────


def index_page(config: Config, link: Link) -> str:
    start_money, start_lives = config.start_money, config.start_lives
    lines = header("Chokepoint stats reference", None)
    lines += [
        "Every tower, enemy and wave of Chokepoint, with the numbers the game uses.",
        "",
        f"- [Towers]({link('towers.md')}): price, upgrade cost, range, blind spot, "
        "damage, fire rate and DPS per level.",
        f"- [Enemies]({link('enemies.md')}): base stats and how HP and kill money "
        "grow wave by wave.",
        f"- [Waves]({link('waves.md')}): what every wave sends, with its total HP, "
        "kill money and lives at stake.",
        "",
        "## The basics",
        "",
        f"- A run starts with **{money(start_money)}** and **{start_lives} lives**.",
        f"- Clearing wave {WIN_WAVE} wins the run; endless mode carries on after it. "
        "The HUD calls a wave a *round*.",
        f"- Waves 1 to {config.last_authored} are authored in "
        f"[`config/waves.yaml`]({REPO}/blob/main/config/waves.yaml); later ones are "
        "generated by the game.",
        f"- Selling a tower refunds {SELL_REFUND:.0%} of everything spent on it "
        "(purchase plus upgrades), rounded down.",
        "- A ground tower whose HP runs out stays on its tile as a wreck, which "
        f"doesn't fire. Repairing it costs {REPAIR_SHARE:.0%} of everything spent "
        f"on it; selling it refunds {WRECK_SELL_REFUND:.0%}.",
        "- An obstacle on the map can be cleared, which frees its tile for the rest of "
        "the run: "
        + ", ".join(f"{n} {money(p)}" for n, p in config.obstacle_prices.items())
        + ".",
        "",
        "## Units",
        "",
        f"- Distances are in pixels (px); a tile is {TILE_SIZE} px.",
        f"- The game runs {TICKS_PER_SECOND} ticks per second at x1 speed. Movement "
        "speeds are in px per tick, and in px per second at x1. x2 and x4 speed "
        "everything up evenly.",
        "- Times are in milliseconds (ms) or seconds (s) of game time.",
        "- Money is in coins ($). Lives lost is how many lives an enemy costs when it "
        "escapes.",
        "",
        "## Sources",
        "",
        f"The pages are generated from [`config/towers.yaml`]({REPO}/blob/main/config/"
        f"towers.yaml), [`config/enemies.yaml`]({REPO}/blob/main/config/enemies.yaml), "
        f"[`config/waves.yaml`]({REPO}/blob/main/config/waves.yaml), "
        f"[`config/obstacles.yaml`]({REPO}/blob/main/config/obstacles.yaml) and "
        f"[`config/settings.yaml`]({REPO}/blob/main/config/settings.yaml). CI fails "
        "when they no longer match, and the wiki copy is refreshed from them on every "
        "change merged to `main`.",
    ]
    return "\n".join(lines) + "\n"


def towers_page(cfg: Config, link: Link) -> str:
    config, names = cfg.towers, cfg.tooltips
    lines = header("Towers", link)
    lines += [
        "Per level. **Cost** is what reaching that level costs (the buy price at "
        "level 1, the upgrade price after); **Total spent** adds up every step; "
        f"**Sell refund** is {SELL_REFUND:.0%} of the total. A wreck (a tower out "
        f"of HP) costs **Repair**, {REPAIR_SHARE:.0%} of the total, to bring back, "
        f"or sells for **Wreck refund**, {WRECK_SELL_REFUND:.0%}. **Range** and **Blind "
        "spot** are radii in px: a tower can target an enemy when blind spot < "
        "distance <= range. **Reload** is the time between shots; **DPS** is damage "
        "per second against one target (damage / reload). The game checks reloads "
        f"once per tick (1/{TICKS_PER_SECOND} s), so a real reload can run up to one "
        "tick longer. **DPS per $** is DPS divided by the total spent. **HP** is "
        "how much tank fire the tower takes before it is a wreck. A tower fires once "
        "its turret points at the enemy.",
        "",
    ]
    for tower_type in GROUND_TOWER_TYPES:
        i = tower_type - 1
        lines += [f"## {tower_type}. {names[tower_type].name}", ""]
        lines += [picture_line(cfg.tower_pictures[tower_type]), ""]
        lines += [
            f"{names[tower_type].strength}. {names[tower_type].weakness}. "
            f"Its turret turns {config.turn_rate(tower_type)}° per second. "
            f"{against_planes(config.air_share(tower_type))}",
            "",
        ]
        rows = []
        spent = 0
        for j in range(config.max_levels[i]):
            cost = config.prices[i][j]
            spent += cost
            damage = config.damages[i][j]
            reload_ms = config.speeds[i][j]
            dps = damage * 1000 / reload_ms
            hps = config.hps[i]
            min_range = config.min_ranges[i][j]
            rows.append(
                [
                    str(j + 1),
                    money(cost),
                    money(spent),
                    money(spent * round(SELL_REFUND * 100) // 100),
                    money(spent * round(REPAIR_SHARE * 100) // 100),
                    money(spent * round(WRECK_SELL_REFUND * 100) // 100),
                    tiles(config.ranges[i][j]),
                    tiles(min_range) if min_range else "-",
                    str(damage),
                    f"{reload_ms:,} ms",
                    num(1000 / reload_ms, 2),
                    num(dps),
                    num(dps / spent, 3),
                    "-" if hps is None else str(hps[j]),
                ]
            )
        lines += [
            table(
                [
                    "Level",
                    "Cost",
                    "Total spent",
                    "Sell refund",
                    "Repair",
                    "Wreck refund",
                    "Range (px)",
                    "Blind spot (px)",
                    "Damage",
                    "Reload",
                    "Shots/s",
                    "DPS",
                    "DPS per $",
                    "HP",
                ],
                rows,
            ),
            "",
        ]
    lines += strike_section(cfg.strike, cfg.tower_pictures[PLANE_TYPE])
    return "\n".join(lines) + "\n"


def against_planes(share: float) -> str:
    if not share:
        return "It can't target enemy planes."
    if share == 1:
        return "It hits enemy planes with its full damage."
    return f"Enemy planes take {share:.0%} of its damage (at least 1)."


def picture_line(pictures: list[Picture]) -> str:
    return " ".join(p.markdown() for p in pictures)


def strike_section(
    strike: AirStrikeConfig,
    pictures: list[Picture],
) -> list[str]:
    bombs_per_s = 1000 / BOMB_DROP_INTERVAL_MS
    speed = strike.plane_speed
    levels = range(len(strike.radius))
    lines = [
        "## Air strike",
        "",
        picture_line(pictures),
        "",
        f"A skill, not a tower: it is unlocked once per run for "
        f"{money(strike.price)}, then free to use whenever its cooldown is over. "
        "You pick the line; the planes enter at one edge of the map and leave at "
        f"the other at {speed:g} px/tick ({speed * TICKS_PER_SECOND:,g} px/s), "
        f"each dropping a bomb every {BOMB_DROP_INTERVAL_MS} ms "
        f"({num(bombs_per_s, 1)} a second). A bomb deals its damage to every "
        "enemy inside its splash radius where it lands. Planes have no HP, and their "
        "bombs do nothing to enemy planes. The cooldown runs on game time from the launch. A squadron flies in "
        "formation; planes in a second row bomb the same lanes again.",
        "",
        "### Bombs",
        "",
        table(
            ["Level", "Upgrade price", "Splash radius (px)", "Damage per bomb"],
            [
                [
                    str(j + 1),
                    money(strike.prices["bombs"][j - 1]) if j else "-",
                    str(strike.radius[j]),
                    str(strike.damage[j]),
                ]
                for j in levels
            ],
        ),
        "",
    ]
    for track, title, header_names, rows in (
        (
            "squadron",
            "Squadron",
            ["Planes", "Formation width (px)", "Formation length (px)"],
            [
                [
                    str(len(formation)),
                    num(2 * max(abs(side) for side, _ in formation)),
                    num(max(back for _, back in formation)),
                ]
                for formation in strike.formations
            ],
        ),
        ("cooldown", "Cooldown", ["Seconds"], [[str(v)] for v in strike.cooldown_s]),
    ):
        lines += [
            f"### {title}",
            "",
            table(
                ["Level", "Upgrade price", *header_names],
                [
                    [
                        str(j + 1),
                        money(strike.prices[track][j - 1]) if j else "-",
                        *row,
                    ]
                    for j, row in enumerate(rows)
                ],
            ),
            "",
        ]
    return lines


def enemies_page(config: Config, link: Link, last_wave: int) -> str:
    stats = config.enemies
    lines = header("Enemies", link)
    lines += [
        "## Base stats",
        "",
        "Before wave scaling. **Speed** is the walking speed along the path. "
        "**Lives lost** is what an enemy costs when it reaches the exit. A plane flies "
        "straight across the map, over everything, along a line drawn at random for "
        f"each run (at least {PLANE_WAVES.min_line:,} px long), and costs them when it "
        "has crossed; which "
        f"towers can hit it is on the [Towers]({link('towers.md')}) page.",
        "",
    ]
    rows = []
    for enemy_type, s in sorted(stats.items()):
        rows.append(
            [
                str(enemy_type),
                config.enemy_pictures[enemy_type].markdown(),
                enemy_name(enemy_type),
                f"{s.hp:,}",
                f"{s.speed:g} px/tick ({s.speed * TICKS_PER_SECOND:g} px/s)",
                money(s.kill_money),
                str(s.damage),
            ]
        )
    lines += [
        table(
            [
                "#",
                "Picture",
                "Enemy",
                "Base HP",
                "Speed",
                "Base kill money",
                "Lives lost",
            ],
            rows,
        ),
        "",
        "## Tanks",
        "",
        "Tanks fire at the nearest working ground tower in range, chipping its HP "
        "until it is a wreck. The air strike's planes can't be hit.",
        "",
    ]
    rows = []
    for enemy_type in TANK_TYPES:
        # The game's own defaults for keys enemies.yaml leaves out.
        gun_range, interval_ms, bullet_damage = tank_weapon(stats[enemy_type])
        if interval_ms > 0:
            interval, dps = f"{interval_ms:,} ms", bullet_damage * 1000 / interval_ms
        else:  # fires on every tick it has a tower in range
            interval, dps = "every tick", bullet_damage * TICKS_PER_SECOND
        rows.append(
            [
                str(enemy_type),
                enemy_name(enemy_type),
                tiles(gun_range),
                interval,
                str(bullet_damage),
                num(dps),
            ]
        )
    lines += [
        table(
            ["#", "Enemy", "Range (px)", "Fire interval", "Shell damage", "DPS"], rows
        ),
        "",
        "## Scaling per wave",
        "",
        "HP and kill money grow linearly with the wave: base x (1 + 0.25 x "
        "(wave - 1)), rounded down, and kill money is at least $1. Speed, lives lost "
        "and the tanks' guns don't change. Each cell is **HP / kill money** of one "
        "enemy spawned in that wave.",
        "",
    ]
    types = sorted(stats)
    rows = []
    for wave in range(1, last_wave + 1):
        cells = []
        for enemy_type in types:
            hp, reward = scaled_enemy(enemy_type, wave)
            cells.append(f"{hp:,} / {money(reward)}")
        rows.append([str(wave), *cells])
    lines += [
        table(["Wave", *(f"{t}. {enemy_name(t)}" for t in types)], rows),
        "",
        f"The table stops at wave {last_wave}; the same rule continues in endless "
        "mode.",
    ]
    return "\n".join(lines) + "\n"


def waves_page(config: Config, link: Link, last_wave: int) -> str:
    stats = config.enemies
    waves = all_waves(config.waves, last_wave)
    last_authored = config.last_authored
    start_money = config.start_money
    lines = header("Waves", link)
    lines += [
        "What each wave sends, in spawn order; the planes are spread over its last "
        f"{1 - PLANE_WAVES.after:.0%}. **Interval** is the time between two "
        "spawns. **Total HP** and **Kill money** add up every enemy of the wave at "
        f"that wave's scaling (see [Enemies]({link('enemies.md')})). **Lives at "
        "stake** is what the wave costs if every enemy escapes. **Money if all "
        f"killed** is the starting {money(start_money)} plus every kill so far, "
        "before anything is spent.",
        "",
        f"Clearing wave {WIN_WAVE} wins the run. Waves after {last_authored} are "
        f"generated by the game (endless mode): the mix of wave {last_authored}, "
        "every group growing each wave (tanks more slowly) and the spawn interval "
        f"shortening down to a floor of {WaveManager.MIN_ENDLESS_INTERVAL_MS} ms. "
        f"The first {ENDLESS_SAMPLE} are listed.",
        "",
    ]
    rows = []
    bank = start_money
    for wave, (groups, interval, authored) in waves.items():
        count = sum(n for _, n in groups)
        total_hp = total_money = 0
        for enemy_type, n in groups:
            hp, reward = scaled_enemy(enemy_type, wave)
            total_hp += hp * n
            total_money += reward * n
        lives = sum(stats[t].damage * n for t, n in groups)
        bank += total_money
        label = str(wave)
        if wave == WIN_WAVE:
            label += " (win)"
        elif not authored:
            label += " (endless)"
        enemies = ", ".join(f"{n}x {enemy_name(t)}" for t, n in groups)
        rows.append(
            [
                label,
                enemies,
                str(count),
                f"{interval:,} ms",
                f"{total_hp:,}",
                money(total_money),
                str(lives),
                money(bank),
            ]
        )
    lines += [
        table(
            [
                "Wave",
                "Enemies",
                "Count",
                "Interval",
                "Total HP",
                "Kill money",
                "Lives at stake",
                "Money if all killed",
            ],
            rows,
        ),
    ]
    return "\n".join(lines) + "\n"


def pages(link: Link = docs_link, config: Config | None = None) -> dict[str, str]:
    """Each docs/stats/ file name with the text it should hold."""
    config = load_config() if config is None else config
    last_wave = config.last_authored + ENDLESS_SAMPLE
    return {
        "README.md": index_page(config, link),
        "towers.md": towers_page(config, link),
        "enemies.md": enemies_page(config, link, last_wave),
        "waves.md": waves_page(config, link, last_wave),
    }


def wiki_pages(config: Config | None = None) -> dict[str, str]:
    """The same pages under their wiki names, linking to each other there."""
    note = (
        "> Mirrored from [`docs/stats/`]"
        f"({REPO}/tree/main/docs/stats) by a workflow; edits made here are "
        "overwritten.\n\n"
    )
    return {
        PAGES[name] + ".md": text.replace("\n\n", "\n\n" + note, 1)
        for name, text in pages(wiki_link, config).items()
    }


def extra_pages(out: Path, wanted: dict[str, str]) -> list[str]:
    """`*.md` files in `out` that aren't among the `wanted` pages."""
    return sorted(p.name for p in out.glob("*.md") if p.name not in wanted)


def stale_pages(out: Path = OUT, wanted: dict[str, str] | None = None) -> list[str]:
    """docs/stats/ files that are missing or differ from what they should hold,
    then `*.md` files there that are no longer generated."""
    wanted = pages() if wanted is None else wanted
    stale = []
    for name, text in wanted.items():
        path = out / name
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
    return stale + extra_pages(out, wanted)


def write(out: Path, files: dict[str, str], prune: bool = False) -> None:
    """Write `files` into `out`; `prune` also deletes the `*.md` files there
    that aren't among them (pages no longer generated)."""
    out.mkdir(parents=True, exist_ok=True)
    if prune:
        for name in extra_pages(out, files):
            (out / name).unlink()
    for name, text in files.items():
        # newline="\n": the same bytes on every OS, so --check agrees with CI.
        with open(out / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--wiki"]:
        if len(args) != 2:
            print("usage: gen_stats.py --wiki <dir>")
            return 2
        config = load_config()
        write(Path(args[1]), wiki_pages(config))
        write_images(Path(args[1]), all_pictures(config))
        return 0
    if args == ["--check"]:
        config = load_config()
        stale = stale_pages(wanted=pages(config=config))
        stale += stale_images(OUT, all_pictures(config))
        if stale:
            print(
                ", ".join(f"docs/stats/{name}" for name in stale)
                + " out of date or no longer generated: run scripts/gen_stats.py"
            )
            return 1
        return 0
    if args:
        print(__doc__)
        return 2
    config = load_config()
    write(OUT, pages(config=config), prune=True)
    write_images(OUT, all_pictures(config), prune=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
