<h1 align="center">
  <img src="assets/images/branding/logo.png" alt="Chokepoint" width="100%">
</h1>

<div align="center">

[![CI](https://github.com/vectorviolet/chokepoint/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vectorviolet/chokepoint/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/vectorviolet/chokepoint)](https://github.com/vectorviolet/chokepoint/releases/latest)
[![License: MIT](https://img.shields.io/github/license/vectorviolet/chokepoint)](LICENSE)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/vectorviolet/chokepoint/badges/coverage.json)](https://github.com/vectorviolet/chokepoint/actions/workflows/ci.yml)
[![Python 3.12+ | pygame-ce](https://img.shields.io/badge/python-3.12%2B%20%7C%20pygame--ce-3776AB?logo=python&logoColor=white)](https://github.com/pygame-community/pygame-ce)

</div>

Chokepoint is a 2D tower defense game: defend a winding path through 25 rounds of escalating enemies, then keep going in endless mode, by buying, placing and upgrading towers on a Tiled-authored map. Built with [pygame-ce](https://github.com/pygame-community/pygame-ce) on the author's own [pygamine](https://github.com/vectorviolet/pygamine) engine layer.

![Gameplay with tower fire, enemy HP bars and kill rewards](docs/preview.gif)

## Download

[![Available on itch.io](https://static.itch.io/images/badge.svg)](https://umutcanekinci.itch.io/chokepoint)

**Play in your browser:** starting with the next release, the [itch.io page](https://umutcanekinci.itch.io/chokepoint) also has a web version for desktop browsers (not phones or tablets).

Grab a ready-to-play build for your OS from [itch.io](https://umutcanekinci.itch.io/chokepoint) or the [latest GitHub release](https://github.com/vectorviolet/chokepoint/releases/latest) — no Python required. On Windows, run the installer, or unzip and run:

| OS | Run |
|----|-----|
| Windows | Run `chokepoint-windows-setup.exe` (choose the language and the install folder, e.g. `C:\Games`; it adds a Start Menu shortcut and, if you tick it, a desktop one), or extract `chokepoint-windows.zip` and run `chokepoint.exe` |
| macOS | Extract `chokepoint-macos.zip`, open `Chokepoint.app` |
| Linux | Extract `chokepoint-linux.zip`, run `./chokepoint/chokepoint` |

<details>
<summary>First launch on macOS or Windows</summary>

> macOS Gatekeeper: the app is unsigned, so macOS blocks the first launch. Open **System Settings → Privacy & Security**, click **Open Anyway** next to Chokepoint, then **Open** (or run `xattr -dr com.apple.quarantine Chokepoint.app`).
>
> Windows SmartScreen: the app is unsigned, so the first launch shows **"Windows protected your PC."** Click **More info → Run anyway**. This is Microsoft's download-reputation check, not a virus warning — brand-new unsigned executables always trigger it.

</details>

**Where your saves are.** The downloaded game keeps its settings and saved runs (`save.json`, `save_2.json`, `save_3.json`, one per slot) in your user-data folder, so they survive an uninstall or an update: `%APPDATA%\VectorViolet\chokepoint\saves` on Windows, `~/Library/Application Support/VectorViolet/chokepoint/saves` on macOS, `~/.local/share/VectorViolet/chokepoint/saves` on Linux (`$XDG_DATA_HOME` if set). In the browser they are in the browser's local storage. Running from source keeps them in a `saves/` folder in the project. Saves from older downloads are not moved over: they are in the `saves` folder inside the old game folder (`chokepoint\_internal\saves` in the Windows zip, inside the app bundle on macOS, `chokepoint/_internal/saves` on Linux); copy `save.json` and `settings.json` into the new folder by hand if you want them. Installing over an old unzipped folder removes them.

## Logs

The game keeps a log of each session (the last 10), with the traceback if it crashes. **Please send the newest ones along with a bug report.** **Settings → Game → Logs → Open folder** shows them; the downloaded game keeps them in `%APPDATA%\VectorViolet\chokepoint\logs` on Windows, `~/Library/Application Support/VectorViolet/chokepoint/logs` on macOS and `~/.local/share/VectorViolet/chokepoint/logs` on Linux (`$XDG_DATA_HOME` if set). Running from source keeps them in a `logs/` folder in the project. The browser version keeps no log files. Nothing is uploaded.

## Features

- Three towers (rapid gun, homing missile, heavy cannon) with upgrade paths, buy tooltips and a stats panel with upgrade previews.
- An air strike skill with a cooldown: pick a tile and a direction, and a squadron bombs across the map in formation; upgrade its bombs, its planes and its cooldown.
- Obstacles you can pay to clear, opening new build tiles.
- Enemy planes that fly straight across the map, along another line in every run: only guns and missiles hit them.
- Armed tanks that shoot back and can knock out your towers: repair the wrecks or sell them.
- 25 rounds, a victory screen, then endless mode; runs are saved in three slots and can be continued.
- Game speed x1, x2 and x4, auto-pause between rounds and continuous placement.
- A live battle plays itself behind the main menu.
- Kill rewards, hit flashes and explosions, with a "reduce flashing" setting.
- English and Turkish, with window, audio and gameplay settings.
- Edge-scrolling, zooming camera over a large map.

## Screenshots

| Main menu with a live battle | Gameplay and kill feedback |
|---|---|
| ![Main menu over an animated battle](docs/screenshots/01_menu.png) | ![Round 15 with mixed towers, enemy HP bars and flying reward coins](docs/screenshots/02_gameplay.png) |

| Placing a tower: range ring and build tiles | Tank fight: tower HP bars and a wrecked tower |
|---|---|
| ![Placing a homing missile tower with its range ring over the build grid](docs/screenshots/08_placing_tower.png) | ![A tank shooting towers, with their HP bars and the wreck of a destroyed one](docs/screenshots/11_tank_fight.png) |

| Air strike with a plane's info panel | Tower stats and upgrade previews |
|---|---|
| ![A squadron of five planes bombing a wave in formation, with a plane's info panel](docs/screenshots/12_plane_bombing.png) | ![Selected missile tower showing range, HP and next-level stat previews](docs/screenshots/03_upgrades.png) |

## Towers and enemies

| Tower | Role |
|---|---|
| Rapid gun | Cheap starter that fires fast but short and light; half damage to planes |
| Homing missile | Tracks its target, planes too; fires much faster with upgrades |
| Heavy cannon | Long range and heavy hits, but can't hit planes or enemies up close |

Six enemy types march in, from the basic grunt to the siege tank, and from round 16 gray planes fly
straight across the map; every run has its own line, and red arrows show it a round ahead. The two tank types are armed:
they fire on the nearest working tower in range until it is a wreck. A wreck keeps its tile
and level, doesn't fire, and can be repaired (50% of what the tower cost) or sold (30%); **R**
repairs as many as your money covers, the cheapest first. The air strike is unlocked once per run; after that it is free whenever its cooldown is over,
and **U** opens its upgrades. Every number (prices, ranges, DPS,
enemy HP and rewards, each wave's contents) is on the wiki:
[Stats](https://github.com/vectorviolet/chokepoint/wiki/Stats),
[Towers](https://github.com/vectorviolet/chokepoint/wiki/Stats-Towers),
[Enemies](https://github.com/vectorviolet/chokepoint/wiki/Stats-Enemies) and
[Waves](https://github.com/vectorviolet/chokepoint/wiki/Stats-Waves).

## Controls

The keys below are the defaults; change them in Settings > KEYS (Esc, F11, the arrows and the number pad stay as they are).

| Action | Input |
|---|---|
| Pick a tower to buy | Click it in the bottom bar, or press 1–3 |
| Place it / cancel | Left click a green tile / right click |
| Inspect a tower, plane or enemy | Left click it |
| Upgrade or sell a tower | Click the tower, then the arrow or the money bag in its info panel, or press E / X |
| Clear a bush, plant or rock | Click it, then Clear in its panel |
| Repair a wrecked tower | Click the wreck, then the wrench in its info panel, or press E |
| Repair all wrecks | R, or the wrench button |
| Select an area | Hold the left button and drag over the map, then choose in the menu: upgrade, repair, clear, buy on every free tile or sell; E, R and X do the same for the area. With a tower picked, the drag fills the area with it |
| Select every tower | Ctrl+A |
| Keep placing | Shift, or the circular-arrows button |
| Start / pause the rounds | Space, or the play button |
| Game speed (x1 / x2 / x4) | F, or the speed button |
| Pause after each round (on / off) | P, or the hourglass button |
| Air strike: unlock, aim, cancel | 4, or the round button; the line runs through the tile under the cursor, the wheel turns it, left click launches, right click cancels |
| Air strike upgrades | U, or the arrow on the button |
| Scroll the map | W A S D or the arrow keys; or the mouse at a screen edge; or hold the right button and drag |
| Zoom the map | Mouse wheel |
| Hide the HUD / fullscreen | Tab / F11 |
| Pause menu | Esc |

The menus, Settings and the popups work without a mouse: arrows or W A S D move (left and right also change a setting), Enter or Space confirm, Esc goes back.

## Under the hood

- **Engine:** built on [pygamine](https://github.com/vectorviolet/pygamine), the author's own engine layer, pinned as a git submodule in `src/pygamine/`.
- **Simulation:** gameplay runs on a fixed tick independent of the frame rate, so pausing and x2/x4 speeds stay consistent. The same battle code drives the real game and the menu demo ([architecture](docs/ARCHITECTURE.md)).
- **Targeting:** towers and tanks find targets through per-tick spatial grids, tested to pick exactly what a full scan would ([ADR 0004](docs/decisions/0004-grid-targeting.md)).
- **Balance:** a headless simulator plays whole runs with scripted strategy bots and writes per-wave reports ([`scripts/balance_sim.py`](scripts/balance_sim.py), [ADR 0007](docs/decisions/0007-headless-balance-simulator.md)).
- **Quality:** a large pytest suite with coverage, plus mypy, ruff and codespell, run in [CI](.github/workflows/ci.yml); `main` is protected and changes land through pull requests.
- **Docs from config:** the stats reference and the wiki's stats pages are generated from the YAML config, and CI fails when they are stale ([`scripts/gen_stats.py`](scripts/gen_stats.py)).
- **Release pipeline:** a version tag builds Windows, macOS, Linux and browser (pygbag) bundles and publishes them to GitHub Releases and itch.io ([`release.yml`](.github/workflows/release.yml)).
- **History:** every feature and design decision has a [devlog](docs/devlog/README.md) entry, and architecture choices an [ADR](docs/decisions/README.md).

## Running from source

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/), which also installs the pygamine engine from its submodule.

```bash
git clone --recurse-submodules https://github.com/vectorviolet/chokepoint.git
cd chokepoint
uv sync
uv run python __main__.py
```

Tests, code style, releases and the other contributor details are in [CONTRIBUTING.md](CONTRIBUTING.md); how the code fits together is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Links

- [Wiki](https://github.com/vectorviolet/chokepoint/wiki): [stats reference](https://github.com/vectorviolet/chokepoint/wiki/Stats)
- [Roadmap](https://github.com/vectorviolet/chokepoint/milestone/1): the 1.0 milestone
- [Devlog](docs/devlog/README.md) and [changelog](CHANGELOG.md)

## Credits

Art, UI, and sound from [Kenney](https://www.kenney.nl/) — [Tower Defense (Top-Down)](https://www.kenney.nl/assets/tower-defense-top-down), [UI Pack](https://www.kenney.nl/assets/ui-pack), [Impact Sounds](https://www.kenney.nl/assets/impact-sounds), and [Smoke Particles](https://www.kenney.nl/assets/smoke-particles). Coin pickup art from [La Red Games — Gems & Coins](https://laredgames.itch.io/gems-coins-free). Fonts: [Anton](https://fonts.google.com/specimen/Anton) and [Fira Sans](https://fonts.google.com/specimen/Fira+Sans) (SIL OFL). Music: [Sakura Girl - Clown](https://hypeddit.com/sakuragirl/clown). Full list with licenses in [CREDITS.md](CREDITS.md).

## Author

[Umutcan Ekinci](https://www.linkedin.com/in/umutcanekinci/)

Built with Claude Code as a coding assistant; game design, art direction, playtesting and review by me.

## License

See [LICENSE](LICENSE) (MIT). It covers the code and the game's own art (the icon, AI-generated
or not). Bundled third-party assets keep their own licenses, listed in [CREDITS.md](CREDITS.md).
