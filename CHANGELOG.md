# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This file is the short list of what changed. The [devlog](docs/devlog/README.md) has the detailed,
illustrated history of features and design decisions (options, choice and why), and
[docs/decisions](docs/decisions/README.md) has the architecture decision records.

Sections follow Keep a Changelog's order (Added, Changed, Deprecated, Removed, Fixed, Security).
"Development" is this project's extra last section, for tooling, CI and docs changes.

## [Unreleased]

### Added

- Select an area: hold the left button and drag over the map, then upgrade, repair, clear, buy on every free tile or sell everything in it from one menu (E, R and X work on it too); with a tower picked, the drag fills the area with it; Ctrl+A selects every tower and wreck ([#300](https://github.com/vectorviolet/chokepoint/pull/300), [devlog](docs/devlog/2026-12-29-area-select.md)).
- Enemy planes from wave 16 on: they fly straight from the entrance to the exit, and only guns (half damage) and missiles can hit them; red arrows show their line in wave 15, and the air strike now always flies the green plane ([#PRNUM](https://github.com/vectorviolet/chokepoint/pull/PRNUM), [devlog](docs/devlog/2026-12-31-enemy-planes.md)).

### Changed

- Gentler first waves for new players: a run starts with $300 instead of $200, waves 3 to 10 send more grunts and fewer fast runners and bruisers, and waves 11 to 13 climb in even steps, with the first heavy in wave 13 ([#301](https://github.com/vectorviolet/chokepoint/pull/301), [devlog](docs/devlog/2026-12-29-gentler-first-waves.md)).
- Turrets sit centered on their platforms and turn without wobbling, muzzle flashes start at the barrels' tips, firing cannons and flying missiles leave a little smoke, and missiles are launched from their launcher: levels 2 and 3 fire their two in turn, twice as often for half the damage each; every tower now turns to its enemy before it fires, the gun faster and the cannon slower, and many towers firing no longer drown out other sounds ([#306](https://github.com/vectorviolet/chokepoint/pull/306), [devlog](docs/devlog/2026-12-31-turrets-and-smoke.md)).

### Fixed

- A quick right click cancels the placement, the selection and the air strike's aim also while the mouse moves a little; a right-drag, fast or slow, never does ([#297](https://github.com/vectorviolet/chokepoint/pull/297), [devlog](docs/devlog/2026-12-08-camera-controls.md)).
- A map full of towers no longer drags the game into slow motion: a run with 1,300 cannons keeps real time at x4 and draws at least about twice as fast ([#304](https://github.com/vectorviolet/chokepoint/pull/304), [devlog](docs/devlog/2026-12-31-full-map-speed.md)).

### Development

- Mockups for selecting an area of the map and upgrading, repairing, buying, clearing or selling everything in it ([#298](https://github.com/vectorviolet/chokepoint/pull/298), [devlog](docs/devlog/2026-12-29-area-select.md)).

## [1.3.0] – 2026-12-29

### Added

- Session logs with a crash report: a crash shows a message box and leaves the traceback in a log file, and Settings > GAME > Logs opens the logs folder ([#264](https://github.com/vectorviolet/chokepoint/pull/264), [devlog](docs/devlog/2026-12-27-session-logs.md)).
- A tower whose HP runs out stays as a wreck instead of vanishing: repair it (50% of what it cost) or sell it (30%), and repair them all at once with the new button or R; the fading rubble is gone ([#265](https://github.com/vectorviolet/chokepoint/pull/265), [devlog](docs/devlog/2026-12-27-tower-wrecks.md)).
- Resting the pointer on a HUD button that has a key shows its name and key; the tower tooltips show their key too ([#267](https://github.com/vectorviolet/chokepoint/pull/267), [devlog](docs/devlog/2026-12-27-hud-tooltips.md)).
- Pay to clear an obstacle and build on its tile: click a bush or a plant ($50) or a rock ($100), then Clear; a new run has every obstacle back ([#279](https://github.com/vectorviolet/chokepoint/pull/279), [devlog](docs/devlog/2026-12-28-clear-obstacles.md)).
- E upgrades the selected tower (repairs a wreck) and X sells it, both rebindable in Settings > KEYS; the info panel's two buttons show a tooltip with their key ([#280](https://github.com/vectorviolet/chokepoint/pull/280), [devlog](docs/devlog/2026-12-28-tower-keys.md)).
- Three save slots on the Play page, each with its round and date: continue, start or delete a run per slot; your saved run is in the first one ([#286](https://github.com/vectorviolet/chokepoint/pull/286), [devlog](docs/devlog/2026-12-28-save-slots.md)).
- Air strike upgrades: Bombs, Squadron (up to ten planes, in formation) and Cooldown, from the arrow on its button or U ([#283](https://github.com/vectorviolet/chokepoint/pull/283), [devlog](docs/devlog/2026-12-28-air-strike.md))
- F changes the game speed and P turns pause-after-round on or off, both rebindable in Settings > KEYS; every control panel button now has a tooltip with its key ([#289](https://github.com/vectorviolet/chokepoint/pull/289), [devlog](docs/devlog/2026-12-28-hud-keys.md)).
- Before the first round of a new game, arrows travel the enemies' path from the entrance to the exit, with a ring pulsing at each end ([#288](https://github.com/vectorviolet/chokepoint/pull/288), [devlog](docs/devlog/2026-12-28-path-arrows.md)).

### Changed

- Settings > KEYS shows the camera keys and the tower keys as two groups of keys; fixed keys are just gray, with a lock cursor over them, and the arrows move around the tab by position ([#269](https://github.com/vectorviolet/chokepoint/pull/269), [devlog](docs/devlog/2026-12-27-grouped-keys.md)).
- Every menu works by keyboard alone: each setting is one stop that Left and Right change, Esc steps back to the tab first, and the pause, victory and game over popups take the arrows, W A S D, Enter and Space ([#278](https://github.com/vectorviolet/chokepoint/pull/278), [devlog](docs/devlog/2026-12-28-keyboard-navigation.md)).
- The selected tower's upgrade (repair) and sell buttons moved from the map to the bottom of its info panel; an unaffordable one is grayed and its click is refused with a sound ([#273](https://github.com/vectorviolet/chokepoint/pull/273), [devlog](docs/devlog/2026-12-28-tower-buttons-in-the-panel.md)).
- The plane is now the air strike, a skill: unlock it once, aim it at a tile and turn its line with the wheel, then wait out the cooldown; its planes cross the whole map ([#283](https://github.com/vectorviolet/chokepoint/pull/283), [devlog](docs/devlog/2026-12-28-air-strike.md))
- One dark style for the main menu, popups, Credits and the thanks page: a yellow outline marks what the mouse or keyboard is on, each screen has one green main button, the menu reads Play, Settings, Credits, Exit, the pause menu says Resume, and Reset to default asks first ([#290](https://github.com/vectorviolet/chokepoint/pull/290), [devlog](docs/devlog/2026-12-28-dark-menus.md)).

### Removed

- The plane's buy button and the one-time plane upgrade ([#283](https://github.com/vectorviolet/chokepoint/pull/283), [devlog](docs/devlog/2026-12-28-air-strike.md))

### Fixed

- Continue keeps the shots that were in the air: missiles, falling bombs and tank shells land as they would have ([#270](https://github.com/vectorviolet/chokepoint/pull/270), [devlog](docs/devlog/2026-12-27-shots-in-the-save.md)).
- The grayed plane upgrade and Repair all buttons no longer light up under the mouse ([#277](https://github.com/vectorviolet/chokepoint/pull/277)).

### Development

- Bump pygamine to v2.1.0 (the log module); the `web-smoke.yml` workflow pins it ([#264](https://github.com/vectorviolet/chokepoint/pull/264)).
- The frame and load benchmarks measure the canvas size they are asked for (headless they measured 1024x768); the frame-time ceilings follow the true numbers ([#268](https://github.com/vectorviolet/chokepoint/pull/268)).
- CI runs the test suite in three jobs at once; "App game-logic test suite" passes only if all of them did and every test ran once, and combines their coverage ([#275](https://github.com/vectorviolet/chokepoint/pull/275)).

## [1.2.1] – 2026-12-27

### Fixed

- Every Settings change is saved as soon as it is made (a slider when you let go), so reloading or closing the browser tab on the Settings page no longer loses it ([#258](https://github.com/vectorviolet/chokepoint/issues/258)).
- The camera keys no longer stop while Ctrl, Alt or the Windows key counts as held (part of [#254](https://github.com/vectorviolet/chokepoint/issues/254)).
- The web build no longer plays music while the music button shows it off: with the music turned off the background track is not started at startup (the browser starts a track asynchronously, so pausing it right after starting it was lost), and turning the music on starts it ([#255](https://github.com/vectorviolet/chokepoint/issues/255)).

## [1.2.0] – 2026-12-11

### Added

- A Windows installer, `chokepoint-windows-setup.exe` (English or Turkish setup, you pick the folder; Start Menu shortcut, optional desktop shortcut), next to the zips on the GitHub Release ([#197](https://github.com/vectorviolet/chokepoint/pull/197), [devlog](docs/devlog/2026-11-17-user-data-and-installer.md)).
- The game window and taskbar show the game's icon instead of the default pygame one (the downloaded game's executable already had it), and the browser version uses it as its tab favicon ([#210](https://github.com/vectorviolet/chokepoint/pull/210), [devlog](docs/devlog/2026-11-28-window-icon.md)).
- The menus show the game's version in the bottom-right corner (`v1.1.0` in a release, `v1.1.0-dev` from source; never during a battle), with a Settings > DISPLAY toggle "Version label" (on by default) ([#214](https://github.com/vectorviolet/chokepoint/pull/214), [devlog](docs/devlog/2026-11-29-version-label.md)).
- After F11 a small label near the bottom center names the new window mode (on desktop too), and in the browser F11 asks for fullscreen and a notice says progress is saved in this browser and private windows don't keep it ([#214](https://github.com/vectorviolet/chokepoint/pull/214)).
- The mouse cursor is Kenney's: a pointer, a hand over buttons and things you can select, and a crosshair while placing a tower. On desktop it is the system's hardware cursor, so it never lags behind the mouse; the browser build now shows the same Kenney cursor drawn by the game (pygamine's software fallback) instead of the system arrow ([#219](https://github.com/vectorviolet/chokepoint/pull/219), [devlog](docs/devlog/2026-11-30-kenney-cursor.md)).
- While you place a tower the round, lives, selected tower's info panel and the button panel slide out of the way (the coin counter stays); the tower panel hides too with the new Settings > GAME toggle "Hide tower panel while placing" (off by default). Everything returns after a purchase or a right-click cancel ([#222](https://github.com/vectorviolet/chokepoint/pull/222), [devlog](docs/devlog/2026-12-05-placement-hud-and-spend-feedback.md)).
- Spending coins (buying a tower, upgrading a tower or the planes) shows a red floating "-$N" beside the coin counter and tints the counter red for a moment ([#222](https://github.com/vectorviolet/chokepoint/pull/222), [devlog](docs/devlog/2026-12-05-placement-hud-and-spend-feedback.md)).
- Two debug tools for development: F1 shows more (FPS, frame time, frame cap, window, current panel, the object under the mouse and versions) and F2 outlines the buttons and panels of the current screen and names the one under the mouse ([#228](https://github.com/vectorviolet/chokepoint/pull/228)).
- Settings > DISPLAY has a "Frame rate" row (30 to 240, No limit; the entry matching your screen's refresh rate is marked "(SCREEN)" and is the default, a plain frame cap, saved as "screen" so it follows your monitor; hidden in the browser, which paces the frames itself) and a "Show FPS" toggle (a small frame counter in the top-right, off by default). The game speed does not depend on either ([#229](https://github.com/vectorviolet/chokepoint/pull/229), [devlog](docs/devlog/2026-12-07-frame-rate-and-show-fps.md)).
- In a battle F2 also outlines every tower, enemy and shot with the sprite's box, what a shot hits and what a click picks (and the range of the tower under the mouse or selected), and F1's panel counts enemies, towers and shots in flight; the old "StateObject Info" block no longer shows the Play button ([#231](https://github.com/vectorviolet/chokepoint/pull/231), [devlog](docs/devlog/2026-12-07-debug-borders.md)).
- Settings > DISPLAY > UI scale (80 / 90 / 100 / 110 / 125%), applied a moment after the last click ([#232](https://github.com/vectorviolet/chokepoint/pull/232)). The default UI is now 80% of its old size (that is the new 100%; 125% is the old size, and the browser version starts there); the music button, counters and tower info panel keep to the corner, and the buy bar's last price no longer sticks out at 1280x720. The Credits Back button is the size of Settings' Back ([devlog](docs/devlog/2026-12-07-ui-scale.md)).
- Camera controls: W A S D and the arrow keys scroll the map in a battle (also while the run is paused or a tower is being placed), and holding the right button and dragging pans it (the map follows the mouse; a drag no longer cancels placing or the selection, a plain right click still does). Settings > CONTROLS has Edge scroll and Right-drag pan checkboxes (both on by default) and Scroll speed and Drag speed sliders (25 to 200%, default 100%) ([#236](https://github.com/vectorviolet/chokepoint/pull/236), [devlog](docs/devlog/2026-12-08-camera-controls.md)).
- Settings > KEYS: rebind the keys (move, start / pause, keep placing, hide HUD, towers 1 to 4, upgrade planes). Click a row and press a key; a key already in use asks to swap; Esc, F11, the arrows and the number pad stay locked. Saved with the settings, restored by Reset; the 1-4 badges show your keys ([PR #244](https://github.com/vectorviolet/chokepoint/pull/244), [devlog](docs/devlog/2026-12-08-rebindable-keys.md)).

### Changed

- The downloaded game keeps its settings and saved run in your user-data folder (`%APPDATA%\VectorViolet\chokepoint\saves` on Windows, and the macOS and Linux equivalents) instead of inside the game folder, so an uninstall or update keeps them. Old saves (in `_internal\saves` of the old game folder) are not moved over. Running from source and the browser version are unchanged ([#197](https://github.com/vectorviolet/chokepoint/pull/197), [ADR 0011](docs/decisions/0011-saves-in-the-user-data-folder.md)).
- The plane-upgrade button is grayed like the tower buy buttons whenever you can't afford the upgrade (it follows your money live; clicking or pressing U is still denied), and once bought it turns yellow, like the other buttons that are on, with its icon in full color ([#205](https://github.com/vectorviolet/chokepoint/pull/205), [devlog](docs/devlog/2026-11-04-planes-icon.md)).
- The floating "+$N" over a kill runs on real time: it keeps rising and fading while the game is paused, and x2/x4 speed no longer hurries it ([#216](https://github.com/vectorviolet/chokepoint/pull/216), [devlog](docs/devlog/2026-11-12-money-hud-on-arrival.md)).
- The GAME setting "Keep selection while buying" is replaced by "Show tower ranges while placing" (off by default): picking a tower to buy now always deselects the selected tower, and with the new setting on the ranges of all ground towers show as one light merged area (one edge around it, no stronger where ranges overlap, a heavy cannon's blind spot a gap only where no other tower covers it) while you place one ([#227](https://github.com/vectorviolet/chokepoint/pull/227), [devlog](docs/devlog/2026-12-06-show-tower-ranges-while-placing.md)).
- The default frame cap is your screen's refresh rate instead of a fixed 165 ([#229](https://github.com/vectorviolet/chokepoint/pull/229), [devlog](docs/devlog/2026-12-07-frame-rate-and-show-fps.md)).
- The Settings title and tab buttons sit 70 px higher (on every tab, with every tab's rows moved up the same amount) to make room for the six DISPLAY rows ([#229](https://github.com/vectorviolet/chokepoint/pull/229), [devlog](docs/devlog/2026-12-07-frame-rate-and-show-fps.md)).
- Settings is one dark panel with the tabs in a strip on its left (plain text; the open one yellow) and one line per setting: the name on the left, the `< value >` control or the slider on the right, thin lines between the rows and a lighter background on the row under the mouse or holding the keyboard focus. The title is the only heading (no logo on this page), Back and Reset are smaller and line up with the panel (Back under the tab strip, Reset under the panel's right edge), and in the browser the GAME tab no longer leaves an empty slot where Skip intro is hidden ([#230](https://github.com/vectorviolet/chokepoint/pull/230), [devlog](docs/devlog/2026-12-07-settings-layout.md)).
- The ON/OFF settings (Show FPS, Reduce flashing, Version label, Skip intro, Pause on focus loss, Show tower ranges while placing, Hide tower panel while placing, and the browser's Fullscreen) are checkboxes instead of `< ON >` with two arrows: a click anywhere on the row switches it, the keyboard has one stop per row, and Enter or Space switches it ([#235](https://github.com/vectorviolet/chokepoint/pull/235), [devlog](docs/devlog/2026-12-08-settings-checkboxes.md)).

### Removed

- The PLAY title on the Play page and the CREDITS title in the credits are gone (they only repeated the button you clicked); Continue sits where PLAY is on the main menu ([#235](https://github.com/vectorviolet/chokepoint/pull/235), [devlog](docs/devlog/2026-12-08-settings-checkboxes.md)).

### Fixed

- The installer only clears `_internal` in a folder that already holds Chokepoint, so a shared folder like `C:\Games` is never wiped.
- "Pause on focus loss" works in the web build: switching to another browser tab or window opens the pause menu, and edge scrolling stops while the page is unfocused ([#204](https://github.com/vectorviolet/chokepoint/pull/204)).
- Starting the music no longer freezes the game for a moment: it is streamed instead of loaded whole first ([#228](https://github.com/vectorviolet/chokepoint/pull/228)).
- The map no longer edge-scrolls behind the victory and game-over popups when the mouse is near a screen edge (it already stopped behind the pause menu) ([#236](https://github.com/vectorviolet/chokepoint/pull/236)).

### Development

- The CI game-logic test job runs coverage with `COVERAGE_CORE=sysmon` (about twice as fast, same coverage numbers) and lists its 25 slowest tests; the README capture test runs its two captures side by side. Every test still runs ([#171](https://github.com/vectorviolet/chokepoint/issues/171)).
- The browser build, the store tools, the devlog index and the spelling word list now come from pygamine, and the window icon is passed to `Application(window_icon=...)`. The browser loading page looks the same, without the white frame around the canvas, and ships PyYAML's license; the weekly store check is pygamine's reusable workflow (vectorviolet/pygamine#77, #78, #79, #82, #70; [#218](https://github.com/vectorviolet/chokepoint/pull/218)).
- The release workflow's installer jobs no longer block or create releases: `installer` runs whenever the Windows zip exists, and `attach-installer` only runs after a successful release.
- Bump pygamine to its `user_data_dir` (and the dependency bumps since v1.0.0); the release workflow builds the installer with Inno Setup (`packaging/chokepoint.iss`), and a test keeps its language list in step with `config/lang/`.
- Bump pygamine to its `packaged_data_dir` and use it for the packaged saves folder, replacing the game's own helper (no behavior change).
- Bump pygamine to d9e89fd (hardware cursor states, the short devlog index command).
- Trim `CLAUDE.md` to what the code can't tell ([#202](https://github.com/vectorviolet/chokepoint/pull/202)).
- The itch.io page's settings live in `docs/store/store.yaml`; `scripts/gen_store.py` renders the description and a checklist from it and checks it against the repo, and a weekly workflow compares the public page with it and keeps one issue open while they differ. The store facts are fixed (HTML kind, Web platform, play in the browser, CREDITS page, LinkedIn author link) ([#207](https://github.com/vectorviolet/chokepoint/pull/207), [devlog](docs/devlog/2026-11-28-store-settings-as-yaml.md)).
- Docs: the itch.io browser embed is 960x540, the standard for every game ([#208](https://github.com/vectorviolet/chokepoint/pull/208)).
- Docs: the store pricing is $0 or donate, suggested $2.00, like every VectorViolet game ([#209](https://github.com/vectorviolet/chokepoint/pull/209)).
- Bump pygamine to 78c9e0e and use its `pygamine.web`, F11 fullscreen, notice and version label instead of the game's own `util/web.py` and `cycle_window_mode` override; the build bundles `pyproject.toml` for the version ([#214](https://github.com/vectorviolet/chokepoint/pull/214)).
- Performance: a frame-time benchmark (`scripts/benchmark_frame.py`), a non-required frame-time workflow (`perf.yml`), per-frame work budgets in the tests, and a faster battle loop: the late-wave frame (300 enemies, 150 towers) takes about half the time; the tank turret is drawn in 2 degree steps, nothing else changes in play ([#223](https://github.com/vectorviolet/chokepoint/pull/223), [devlog](docs/devlog/2026-12-05-frame-time.md)).
- Bump pygamine to v1.1.0 (exact frame cap, streamed music, F1/F2 debug tools); `tests/test_master_volume.py` reads the music volume from `mixer.music`. A new `web-smoke.yml` workflow starts the web build in headless Chrome on pushes to `main` and on demand (not a required check); the debug panel reuses the engine's cached font ([#228](https://github.com/vectorviolet/chokepoint/pull/228)).
- Bump pygamine to v2.0.0: `PanelLoaderExt` is now `PanelLoader`, and a saved or picked window size that doesn't fit the screen is no longer used (the window opens at the automatic size); the tests fake a desktop screen size (`tests/conftest.py`), because their 1x1 test window made every size look too big. The `web-smoke.yml` workflow pins v2.0.0 ([#251](https://github.com/vectorviolet/chokepoint/pull/251)).
- Docs: the itch.io description ends with a Support section linking to Buy Me a Coffee ([#238](https://github.com/vectorviolet/chokepoint/pull/238)).
- Refactor: the Settings page's code moves out of `Game` into `SettingsScreen` (`src/app/settings_screen.py`) and `Game.__init__` is split into named steps; nothing changes for players ([#239](https://github.com/vectorviolet/chokepoint/pull/239)).
- Refactor: tower config lookups are `TowerConfig` methods, the shot helpers, the enemy factory and the tower type constants are shared, `WaveManager.update` is split into a spawn and a finish-wave step, and `IGameContext` names `tower_grid`; nothing changes for players ([#245](https://github.com/vectorviolet/chokepoint/pull/245)).
- Refactor: the battle's tower update, enemy update and drawing are split into named steps; nothing changes for players ([#246](https://github.com/vectorviolet/chokepoint/pull/246)).
- Refactor: the selected tower's sell and upgrade buttons (`TowerActionButtons`) and the placement mode's drawing (`PlacementOverlay`) are split out of the tower and the placement controller, which keep the rules; nothing changes for players ([#247](https://github.com/vectorviolet/chokepoint/pull/247)).
- Refactor: the pause menu and the victory and game over popups are three `OverlayPanel`s, every way out of a run to the main menu and the start of a run share one step each, and the outlined texts share `render_outlined`; nothing changes for players ([#248](https://github.com/vectorviolet/chokepoint/pull/248)).
- Refactor: `GameState`, towers, enemies and `WaveManager` write and read their own part of the save (`to_save()` / `restore()`) instead of `GameSaveMixin` reaching into their private fields; the save file is byte-identical and old saves load as before, with real saves from v1.0.0 and v1.1.0 as test fixtures; nothing changes for players ([#249](https://github.com/vectorviolet/chokepoint/pull/249)).
- Refactor: `ruff check` now also fails on functions with more than 10 branches or 30 statements and on methods that never use `self` (`src/` only; tests and scripts are exempt), and the towers use pygamine's `SfxPlayer` instead of a duplicate in `domain/protocols.py`; nothing changes for players.

## [1.1.0] – 2026-11-13

The browser version: Chokepoint now runs in a desktop browser (published to itch.io's HTML5 channel), plus a money counter that follows each coin and a Turkish wording fix.

### Added

- Web build support in the game (the browser version for itch.io): no splash, Exit opens a "Thanks for playing" screen with a link to the itch.io page (Turkish text pending the owner's OK), DISPLAY has one Fullscreen toggle (F11 too) instead of the window rows, and translucent blits use pygamine's `ALPHA_BLIT` ([#187](https://github.com/vectorviolet/chokepoint/pull/187), [devlog](docs/devlog/2026-11-12-web-build.md)). Part of #152.

### Changed

- Turkish: the credits button and page title say "YAPIMCILAR" instead of "KREDİLER" ([#193](https://github.com/vectorviolet/chokepoint/issues/193)).
- Bump pygamine to v1.0.0 (the first stable release): the panel loader now links `parent:` children so `active` follows the hierarchy, so the game's own `link_hierarchy` workaround for the settings tabs is gone; the Tiled loader module is now `pygamine.assets.tiledmap`. No gameplay change.
- The money counter follows the kill coins: the number grows as each coin lands (the balance is still paid on the kill), drops at once when you spend, and snaps to the balance when the pause menu or a popup opens, on load and with Reduce flashing. `hud.money_style` in `config/settings.yaml` can switch it to a rolling odometer ([#191](https://github.com/vectorviolet/chokepoint/pull/191), [devlog](docs/devlog/2026-11-12-money-hud-on-arrival.md)).

### Development

- Web build tooling: `scripts/build_web.py` stages the bundle and builds it with a pinned pygbag, the release workflow builds it as `chokepoint-web.zip`, checks it against itch.io's HTML5 limits, and pushes it to the itch.io `html5` channel and attaches it to the release without waiting for the desktop jobs to succeed, CI checks that the bundle stages, and the README and release steps explain the browser version. Part of #152.
- Web build: a readable loading and "click to play" page (black, the logo, a large white status, a green progress bar and a pulsing yellow "CLICK TO PLAY"; all of it is hidden once the game starts, so the canvas fills the page) replaces pygbag's stock gray-on-gray one ([devlog](docs/devlog/2026-11-12-web-build.md)).
- Docs: a `SECURITY.md` (private vulnerability reporting), the itch.io tags and a field-by-field list for the store edit page in `docs/store/README.md` ([#181](https://github.com/vectorviolet/chokepoint/pull/181)).
- Docs: the itch.io theme settings and their contrast check in `docs/store/README.md`.
- Docs: the store checklist matches the live itch.io page (genre, tags, AI disclosure without graphics).
- Docs: a GitHub social preview image (`docs/design/social-preview.png`) and the script that builds it.
- The music file is now `bg.ogg` (transcoded from the same MP3, 7.4 MB to 2.7 MB) so one file works on desktop and in the browser; pygamine is bumped to the commit with `run_async()`, `ALPHA_BLIT` and the `localStorage` saves ([#187](https://github.com/vectorviolet/chokepoint/pull/187), [ADR 0010](docs/decisions/0010-web-build-pygbag.md)).

## [1.0.0] – 2026-11-10

The first stable release: map obstacles, reworked wave balance, a new logo and refreshed store media.

### Added

- Map obstacles authored in Tiled, drawn at their world positions and blocking ground-tower placement across their full bounds; ground towers in an older save that stand on a blocked cell are removed on load and refunded in full ([#167](https://github.com/vectorviolet/chokepoint/pull/167), [devlog](docs/devlog/2026-11-07-map-obstacles.md)).

### Changed

- Wave balance (#10): waves 4 to 6 are gentler, so a normal build no longer leaks there, and waves 11 to 25 are tougher: the first heavy arrives in wave 11, the first tank in wave 15 and the first heavy tank in wave 22, with more enemies and tighter spacing, and waves 26 to 30 now keep climbing from wave 25 instead of dropping back ([#170](https://github.com/vectorviolet/chokepoint/pull/170), [devlog](docs/devlog/2026-11-09-wave-balance.md)).
- New title logo (stencil letters in the game's palette with a crosshair on the O), on the main menu, the README and the store cover; one decorative bush on the map's top grass strip is gone, so its tile can be built on ([#168](https://github.com/vectorviolet/chokepoint/pull/168), [devlog](docs/devlog/2026-11-09-store-media.md)).

### Development

- Balance report: `docs/balance/` and `docs/BALANCE.md` regenerated on the obstacle map, with four charts (lives, income, enemy threat, pressure) drawn by `scripts/balance_charts.py` (matplotlib joins the dev group); no balance number changed ([#169](https://github.com/vectorviolet/chokepoint/pull/169)).
- README: a status badge row (CI, release, license, coverage, Python) under the title, and the official itch.io badge in the Download section ([#153](https://github.com/vectorviolet/chokepoint/pull/153)).
- README: the game's logo replaces the text title, full width, with the badges centered under it ([#155](https://github.com/vectorviolet/chokepoint/pull/155)).
- Stats reference and wiki: a picture next to each tower (platform with its turret, per level) and enemy, generated from the game's asset keys; `--check` compares decoded pixels ([#156](https://github.com/vectorviolet/chokepoint/pull/156), [devlog](docs/devlog/2026-11-05-stats-pictures.md)).
- Wiki: the Home page is a short index (download links, the Stats pages, the README and devlog), kept in `docs/wiki/Home.md` and published by the wiki workflow ([#161](https://github.com/vectorviolet/chokepoint/pull/161)).
- README: rewritten as a front page, with `CONTRIBUTING.md` and `docs/ARCHITECTURE.md` taking the contributor and architecture material ([#158](https://github.com/vectorviolet/chokepoint/pull/158), [devlog](docs/devlog/2026-11-05-readme-front-page.md)).
- itch.io: the store description (`docs/store/description.html`) is rewritten for players, with a checklist for the page's other fields in `docs/store/README.md` ([#163](https://github.com/vectorviolet/chokepoint/pull/163)).
- Docs: removed the unused asset-pack samples and the obsolete store covers from `docs/store/` ([#165](https://github.com/vectorviolet/chokepoint/pull/165)).
- Store media: `scripts/capture_readme.py` retakes the preview GIF and 17 screenshots (placing, tank fight, plane run, enemy HP, settings tabs, Turkish, popups, HUD hidden) plus a plane-run GIF and cover candidates; the README gallery and store notes use them ([#168](https://github.com/vectorviolet/chokepoint/pull/168), [devlog](docs/devlog/2026-11-09-store-media.md)).
- Store cover: `docs/store/cover.png` (the owner's pick: a bomb run on the upper road) with the new logo, made by `scripts/capture_readme.py --covers` ([#168](https://github.com/vectorviolet/chokepoint/pull/168), [devlog](docs/devlog/2026-11-09-store-media.md)).

## [0.4.0] – 2026-11-04

Lines link their PR, or the commit for changes pushed straight to `main` before PRs were required.

### Added

- Clicking a tower opens an info panel with its level, kills, money earned, range, damage, fire
  rate and HP, and previews of what the next upgrade changes
  ([#28](https://github.com/vectorviolet/chokepoint/pull/28),
  [devlog](docs/devlog/2026-10-26-tower-info-panel.md)).
- Clicking a flying plane opens the same panel with its kills, splash, speed, damage and bomb rate
  ([#58](https://github.com/vectorviolet/chokepoint/pull/58),
  [devlog](docs/devlog/2026-10-27-plane-info-panel.md)).
- Clicking an enemy shows its HP as numbers next to its HP bar
  ([#47](https://github.com/vectorviolet/chokepoint/pull/47),
  [devlog](docs/devlog/2026-10-27-enemy-hp-on-click.md)).
- Tooltips on the tower buy buttons: name, one strength and one weakness
  ([#36](https://github.com/vectorviolet/chokepoint/pull/36),
  [devlog](docs/devlog/2026-10-26-buy-button-tooltips.md)).
- A pause menu on Esc or the HUD menu button: Back, Settings, Music on/off and Main menu
  ([#42](https://github.com/vectorviolet/chokepoint/pull/42),
  [devlog](docs/devlog/2026-10-26-pause-menu.md)).
- An optional auto-pause between waves, an hourglass toggle in the HUD saved in the settings
  ([#53](https://github.com/vectorviolet/chokepoint/pull/53),
  [devlog](docs/devlog/2026-10-27-auto-pause.md)).
- A keep-placing toggle (HUD button or Shift press) that keeps the tower type selected after each
  placement ([#48](https://github.com/vectorviolet/chokepoint/pull/48),
  [#72](https://github.com/vectorviolet/chokepoint/pull/72),
  [devlog](docs/devlog/2026-10-27-shift-placement.md),
  [devlog](docs/devlog/2026-10-28-placement-toggle.md)).
- A master volume slider in Settings, above SFX and BGM
  ([#73](https://github.com/vectorviolet/chokepoint/pull/73),
  [devlog](docs/devlog/2026-10-28-master-volume.md)).
- The heavy cannon has a blind spot: it can't hit enemies within 1.5 tiles, shown as a hole in its
  range ring and a row in the info panel
  ([#56](https://github.com/vectorviolet/chokepoint/pull/56),
  [devlog](docs/devlog/2026-10-27-cannon-blind-spot.md)).
- Life lost feedback: a bell and a red pulse at the screen edges when an enemy gets through
  ([#24](https://github.com/vectorviolet/chokepoint/pull/24)).
- Kill reward feedback: a floating "+$N" and coins flying to the money counter
  ([2a98c51](https://github.com/vectorviolet/chokepoint/commit/2a98c51)).
- A sound and a small effect when a tower is placed (dust) or sold (coins)
  ([#41](https://github.com/vectorviolet/chokepoint/pull/41),
  [devlog](docs/devlog/2026-10-26-place-sell-effects.md)).
- An explosion and a sound where each plane bomb lands, sized to its splash
  ([#49](https://github.com/vectorviolet/chokepoint/pull/49),
  [devlog](docs/devlog/2026-10-27-bomb-impacts-and-draw-order.md)).
- Tab hides the whole in-game HUD; a money or lives counter that changes peeks back for a moment
  ([c4f07cf](https://github.com/vectorviolet/chokepoint/commit/c4f07cf),
  [1bc4c4f](https://github.com/vectorviolet/chokepoint/commit/1bc4c4f)).
- A live battle plays behind the main menu
  ([e7cb023](https://github.com/vectorviolet/chokepoint/commit/e7cb023)).
- The credits screen has titled sections, the developer's name with GitHub and itch.io rows, and the
  VectorViolet lockup ([eaee5ec](https://github.com/vectorviolet/chokepoint/commit/eaee5ec),
  [83fd685](https://github.com/vectorviolet/chokepoint/commit/83fd685),
  [2a4f791](https://github.com/vectorviolet/chokepoint/commit/2a4f791),
  [a9f56b8](https://github.com/vectorviolet/chokepoint/commit/a9f56b8),
  [88b08ea](https://github.com/vectorviolet/chokepoint/commit/88b08ea)).
- `CREDITS.md` (replacing `ASSETS.md`) lists every asset's author and license, generated from
  `assets/SOURCES.yaml`; builds ship it with the license texts of every bundled library
  ([0bf865a](https://github.com/vectorviolet/chokepoint/commit/0bf865a),
  [7965095](https://github.com/vectorviolet/chokepoint/commit/7965095),
  [f89057a](https://github.com/vectorviolet/chokepoint/commit/f89057a),
  [823faca](https://github.com/vectorviolet/chokepoint/commit/823faca)).
- Hit enemies and towers flash white for a moment, with a small spark where the shot landed
  ([#104](https://github.com/vectorviolet/chokepoint/pull/104),
  [devlog](docs/devlog/2026-11-03-hit-feedback.md)).
- Killed enemies explode (tanks bigger) and destroyed towers explode and leave scorched rubble
  that fades out ([#109](https://github.com/vectorviolet/chokepoint/pull/109),
  [devlog](docs/devlog/2026-11-03-death-effects.md)).
- Settings > GAME has "Skip intro" (off by default; the game opens straight to the main menu on the
  next launch) and "Pause on focus loss" (on by default; a battle opens the pause menu when the
  window loses focus), and Settings > DISPLAY has "Reduce flashing" (off by default; no white hit
  flash and dimmer explosion fireballs). The map no longer scrolls at the screen edge while the
  window is unfocused
  ([#125](https://github.com/vectorviolet/chokepoint/pull/125),
  [devlog](docs/devlog/2026-11-04-settings-toggles.md)).
- A Language setting (English or Türkçe) on the Settings GAME tab, applied at once and saved; every
  player-visible text now comes from `config/lang/`
  ([#128](https://github.com/vectorviolet/chokepoint/pull/128),
  [devlog](docs/devlog/2026-11-04-language-setting.md)).
- The UPG PLANES button is now an icon (a plane with an arrow, no text, grayed once bought) and the
  U key upgrades the planes the same way
  ([#137](https://github.com/vectorviolet/chokepoint/pull/137),
  [devlog](docs/devlog/2026-11-04-planes-icon.md)).
- A GAME setting, Keep selection while buying (off by default): off, picking a tower to buy
  deselects the selected tower and closes its info panel; on, the selection and its range ring stay
  ([#136](https://github.com/vectorviolet/chokepoint/pull/136),
  [devlog](docs/devlog/2026-11-04-keep-selection-while-buying.md)).

### Changed

- The progression counter reads "Round" instead of "Level", which now means tower upgrades only;
  the README has new screenshots and a GIF
  ([#81](https://github.com/vectorviolet/chokepoint/pull/81),
  [#88](https://github.com/vectorviolet/chokepoint/pull/88),
  [devlog](docs/devlog/2026-10-30-round-counter.md)).
- Ground towers turn their barrels smoothly toward their target instead of snapping (cosmetic only)
  ([#89](https://github.com/vectorviolet/chokepoint/pull/89),
  [devlog](docs/devlog/2026-11-02-smooth-turret-turning.md)).
- A tower you can't afford can't be picked: its buy button is grayed out, and a click plays a
  "denied" sound and blinks the money counter. Blocked tiles tint the tower preview red, and the
  bought plane upgrade shows as maxed ([#72](https://github.com/vectorviolet/chokepoint/pull/72),
  [devlog](docs/devlog/2026-10-28-placement-toggle.md)).
- Planes are drawn above soldiers, tanks and explosions
  ([#61](https://github.com/vectorviolet/chokepoint/pull/61),
  [devlog](docs/devlog/2026-10-27-bomb-impacts-and-draw-order.md)).
- Bombs deal their damage where they land, and sounds no longer cut each other off (a pool of
  sound channels) ([#41](https://github.com/vectorviolet/chokepoint/pull/41),
  [#49](https://github.com/vectorviolet/chokepoint/pull/49),
  [ADR 0001](docs/decisions/0001-sfx-channel-pool.md),
  [ADR 0002](docs/decisions/0002-bombs-damage-at-landing.md)).
- Faster tower targeting with a spatial grid; the targets chosen are unchanged
  ([#51](https://github.com/vectorviolet/chokepoint/pull/51),
  [ADR 0004](docs/decisions/0004-grid-targeting.md)).
- The PLAY and SETTINGS titles use the logo green, and the MAX label, heart and sell images were
  replaced with licensed ones ([ce3b40f](https://github.com/vectorviolet/chokepoint/commit/ce3b40f),
  [3c52f32](https://github.com/vectorviolet/chokepoint/commit/3c52f32),
  [28c9257](https://github.com/vectorviolet/chokepoint/commit/28c9257)).
- pygamine updated from 0.20.1 to 0.27.0: VectorViolet splash and logos, splash fades, the sound
  channel pool, master volume
  ([eaee5ec](https://github.com/vectorviolet/chokepoint/commit/eaee5ec),
  [fbebe72](https://github.com/vectorviolet/chokepoint/commit/fbebe72),
  [4d75a5b](https://github.com/vectorviolet/chokepoint/commit/4d75a5b),
  [6a104ff](https://github.com/vectorviolet/chokepoint/commit/6a104ff),
  [#41](https://github.com/vectorviolet/chokepoint/pull/41),
  [#73](https://github.com/vectorviolet/chokepoint/pull/73)).
- Settings is split into tabs: Display (window size and mode) and Audio (the volume sliders), with
  keyboard navigation across the tabs and rows
  ([#121](https://github.com/vectorviolet/chokepoint/pull/121),
  [devlog](docs/devlog/2026-11-03-settings-tabs.md)).
- Text uses Fira Sans instead of Comic Neue, which lacks the Turkish letters Ğ ğ İ
  ([#128](https://github.com/vectorviolet/chokepoint/pull/128),
  [devlog](docs/devlog/2026-11-04-language-setting.md)).
- Bump pygamine to v0.30.0: InputMap (rebindable key actions) and TooltipManager (tooltips with key
  prompts). No game changes yet; key bindings and tooltips come in their own PRs. The game reads and
  sets `PanelManager.current_panel`, which is now a property in pygamine and behaves the same
  ([#142](https://github.com/vectorviolet/chokepoint/pull/142)).
- The plane-upgrade icon has the plane in the center with the upgrade arrow overlapping it, so it
  looks centered on its button
  ([#147](https://github.com/vectorviolet/chokepoint/pull/147),
  [devlog](docs/devlog/2026-11-04-planes-icon.md)).

### Removed

- The in-game music button; music is toggled from the pause menu and the menus
  ([#42](https://github.com/vectorviolet/chokepoint/pull/42)).
- 1,148 asset files nothing referenced, and a credits image that carried LinkedIn's logo
  ([25f075e](https://github.com/vectorviolet/chokepoint/commit/25f075e),
  [eaee5ec](https://github.com/vectorviolet/chokepoint/commit/eaee5ec)).

### Fixed

- With the HUD hidden (Tab), no sliver of the Level counter or any other HUD group stays on screen
  when its text grows, for example from "Level 1" to "Level 12"
  ([#46](https://github.com/vectorviolet/chokepoint/pull/46)).
- No enemies spawned after continuing a saved run between waves
  ([#26](https://github.com/vectorviolet/chokepoint/pull/26)).
- An explicit 0 in the config (spawn interval, tank stats) was replaced by the default
  ([#27](https://github.com/vectorviolet/chokepoint/pull/27)).
- Shots in flight vanished when their tank died or escaped, or their tower was sold or destroyed;
  plane bombs vanished when their plane left the map
  ([#52](https://github.com/vectorviolet/chokepoint/pull/52),
  [#65](https://github.com/vectorviolet/chokepoint/pull/65),
  [ADR 0003](docs/decisions/0003-shots-outlive-their-source.md)).
- Planes disappeared with half their sprite still on the map
  ([#66](https://github.com/vectorviolet/chokepoint/pull/66),
  [devlog](docs/devlog/2026-10-28-planes-leave-the-map.md)).
- Music turned off in the settings came back on after the splash
  ([#57](https://github.com/vectorviolet/chokepoint/pull/57),
  [devlog](docs/devlog/2026-10-27-music-state-bug.md)).
- Skipping the splash with Space, Enter or a click also pressed PLAY
  ([#73](https://github.com/vectorviolet/chokepoint/pull/73)).
- A click placed a tower on the tile under last frame's cursor, which was wrong after a scroll and
  crashed before the first frame ([#91](https://github.com/vectorviolet/chokepoint/pull/91)).
- Planes drop only bombs that land on the map; the last bombs used to land past the right edge
  ([#97](https://github.com/vectorviolet/chokepoint/pull/97),
  [devlog](docs/devlog/2026-11-03-bombs-land-on-the-map.md)).
- The victory popup opened as round 26 started, with "Round 26" on the HUD behind it; it now opens
  as round 25 is cleared ([#105](https://github.com/vectorviolet/chokepoint/pull/105),
  [devlog](docs/devlog/2026-11-03-victory-on-clear.md)).
- Death effects: a tower's blast and rubble show even if it is sold the same moment; enemy kills no
  longer silence or cut short a falling tower's explosion
  ([#112](https://github.com/vectorviolet/chokepoint/pull/112)).
- The kill-reward coins and the money counter's pop are no longer drawn over the pause menu, victory
  or game over popups; the popups now cover everything from the run
  ([#93](https://github.com/vectorviolet/chokepoint/issues/93)).
- A tower destroyed by tanks can no longer be sold or upgraded in the frame before it is removed
  ([#145](https://github.com/vectorviolet/chokepoint/pull/145)).
- A config enemy or tower HP below 1 or not a whole number is now rejected at startup, so an HP
  bar can never divide by zero ([#146](https://github.com/vectorviolet/chokepoint/pull/146)).

### Development

- Faster tests: pytest-xdist runs them in parallel, and eight long simulation tests are marked
  `slow` and skipped by default; CI still runs everything
  ([#122](https://github.com/vectorviolet/chokepoint/issues/122)).
- An illustrated devlog and architecture decision records, with generated indexes checked in CI
  ([#68](https://github.com/vectorviolet/chokepoint/pull/68),
  [#76](https://github.com/vectorviolet/chokepoint/pull/76)).
- Tools: a load benchmark ([#39](https://github.com/vectorviolet/chokepoint/pull/39)), a play-test
  save script ([#64](https://github.com/vectorviolet/chokepoint/pull/64),
  [devlog](docs/devlog/2026-10-27-playtest-save.md),
  [ADR 0006](docs/decisions/0006-playtest-save-from-game-code.md)), a headless balance simulator
  with strategy bots ([#79](https://github.com/vectorviolet/chokepoint/pull/79),
  [devlog](docs/devlog/2026-10-29-balance-simulator.md),
  [ADR 0007](docs/decisions/0007-headless-balance-simulator.md)), a generated stats reference in
  `docs/stats/` ([#86](https://github.com/vectorviolet/chokepoint/pull/86),
  [devlog](docs/devlog/2026-11-02-stats-reference.md)) and a README capture script
  ([#81](https://github.com/vectorviolet/chokepoint/pull/81),
  [#88](https://github.com/vectorviolet/chokepoint/pull/88)).
- Code checks in CI: ruff ([01f45c8](https://github.com/vectorviolet/chokepoint/commit/01f45c8)),
  mypy with naming and type fixes ([#91](https://github.com/vectorviolet/chokepoint/pull/91),
  [devlog](docs/devlog/2026-11-02-type-checking.md),
  [ADR 0008](docs/decisions/0008-mypy-lenient-start.md)) and codespell with American English
  everywhere ([#92](https://github.com/vectorviolet/chokepoint/pull/92),
  [devlog](docs/devlog/2026-11-03-american-english.md)).
- CI runs on the merge queue, publishes the coverage badge to a `badges` branch and runs push
  builds on `main` only; the smoke test no longer writes to the real saves folder; the pygamine
  sync script checks out the pinned engine commit
  ([#35](https://github.com/vectorviolet/chokepoint/pull/35),
  [#74](https://github.com/vectorviolet/chokepoint/pull/74),
  [#77](https://github.com/vectorviolet/chokepoint/pull/77),
  [#78](https://github.com/vectorviolet/chokepoint/pull/78)).
- Assets regrouped by function, sounds split into `music/` and `sfx/`, every asset's source in
  `assets/SOURCES.yaml`, and `docs/ROADMAP.md` added
  ([77666fd](https://github.com/vectorviolet/chokepoint/commit/77666fd),
  [88581eb](https://github.com/vectorviolet/chokepoint/commit/88581eb),
  [823faca](https://github.com/vectorviolet/chokepoint/commit/823faca),
  [9f67bda](https://github.com/vectorviolet/chokepoint/commit/9f67bda)).
- Dependencies: Pillow 13.0.0 ([#80](https://github.com/vectorviolet/chokepoint/pull/80)),
  setuptools locked at 84.2.1 ([5a3828a](https://github.com/vectorviolet/chokepoint/commit/5a3828a)).
- pygamine updated to 0.28.0: sprites and the window are used without Optional checks
  (`require_image()`, the renderer StateObject keeps, the non-Optional window), and the 0-1 clamps
  use `clamp01()` ([#101](https://github.com/vectorviolet/chokepoint/pull/101)).
- `balance_sim.py --watch --strategy <name>` plays one bot's run in a game window, in real time
  ([#103](https://github.com/vectorviolet/chokepoint/pull/103),
  [devlog](docs/devlog/2026-11-03-watch-the-bots-play.md)).
- Dependabot opens one grouped PR a week with `uv.lock` updates (`.github/dependabot.yml`).
- A CodeRabbit config (`.coderabbit.yaml`) for a trial of automated PR reviews alongside the
  lead's review ([#124](https://github.com/vectorviolet/chokepoint/pull/124)).
- CodeRabbit no longer posts its docstring-coverage pre-merge warning
  ([#126](https://github.com/vectorviolet/chokepoint/pull/126)).
- pygamine bumped to 0.29.0 (localization and `Display`); test fakes updated for `app.display` ([#127](https://github.com/vectorviolet/chokepoint/pull/127)).
- The play-test save turns Skip intro on, so worktree play-tests open on the menu; the game's own
  default stays off ([#136](https://github.com/vectorviolet/chokepoint/pull/136)).

## [0.3.1] – 2026-10-25

### Removed

- The Kenney logo from the credits screen. It isn't covered by the CC0 license of Kenney's asset
  packs; the packs themselves stay credited by name and link.

### Changed

- The startup splash shows pygame-ce's "powered" logo instead of the original pygame logo.
- pygamine updated to 0.20.1.

### Added

- Credit for the music, "Clown" by Sakura Girl, on the credits screen and in `ASSETS.md`.

## [0.3.0] – 2026-10-25

### Changed

- Tower balance: Rapid gun $80 → $100, Missile $220/$480/$850 → $160/$340/$600, Cannon
  $380/$780 → $280/$560. Spamming Rapid guns used to beat every other build, and builds without
  them couldn't get past wave 8; now gun-only, missile/cannon and mixed builds can all win.
- Selling refunds 70% of everything spent on a tower. It used to refund the full price of its
  current level only, so moving a tower was free but selling an upgraded one lost what was paid
  for its earlier levels.
- The game plays the same at any frame rate. Gameplay runs in fixed steps, and every timer runs on
  a game clock that stops while paused. At 60 fps the game used to run at about a third of its
  speed.
- x2 and x4 speed now speed up everything (tower fire, spawns, bombs) instead of only movement,
  which made faster speeds much harder rather than just quicker.
- The camera opens on the path entrance rather than an empty corner of the map.
- Endless waves after wave 30 grow gradually from wave 30's mix instead of jumping to 73 Heavies.
- New Windows app icon.

### Added

- Right click cancels tower placement and clears the selection.

### Fixed

- Starting at a saved window size other than 1920×1080 kept a 1920×1080 map view until the window
  was resized: at 1280×720 the right side of the map, where enemies spawn, couldn't be reached, and
  at 16:10 sizes a black band showed under the map.
- The victory and game-over overlays left an uncovered strip on windows that aren't 16:9.
- The game slowed down while placing a tower (the placement grid now draws 3.5× faster).
- A plane could be selected and sold from the tile it launched from, after it had flown away.

## [0.2.1] – 2026-10-24

### Added

- Scrolling credits in place of the contact panel, restarting on every visit and crediting the
  bundled fonts.
- Tests for the modules that had no coverage.

### Changed

- Titles and buttons use bundled open fonts (Anton and Comic Neue, SIL OFL, credited in `ASSETS.md`)
  instead of the system Impact and Comic Sans, so the game looks the same on every machine.
- Enlarged and recolored the Play and Settings menu titles.
- Startup now opens with the shared splash all the sibling games use: the publisher clip, then
  the pygame logo.
- pygamine updated to 0.19.0, now at `vectorviolet/pygamine`; repo links point at `vectorviolet`.
- The smoke test now runs the game's real `run()`, splash included, instead of stepping frames by hand.

## [0.2.0] – 2026-08-12

### Added

- Game over popup instead of quitting on loss, and a victory popup when wave 25 is cleared.
- A Space-bar shortcut for starting/pausing the game.
- Real app-level test suite (61 tests) and a CI workflow running the `pygamine` engine suite + an app smoke test.

### Changed

- Continue moved above New Game on the Play menu.
- Renamed the `pygame_core` submodule/dependency to `pygamine`.
- Reverted `starting_money` to 200.

### Fixed

- Stale README/CLAUDE.md claims about planes and the enemy roster.
- Escaped anchor tags leaking as visible text in the itch.io description.
- Editable `pygame-core` install not actually taking effect.

## [0.1.4] – 2026-07-08

- Dynamic field of view: camera and UI reflow on canvas resize, shrink-to-fit when the window is
  smaller than authored.

## [0.1.3] – 2026-07-08

- Settings tab: screen-size picker, window mode picker, SFX/BGM volume sliders, Reset to Default.
- A game-save feature with a New Game/Continue/Back submenu.
- itch.io/storefront cover art; docs reorganized under `docs/`.

## [0.1.2] – 2026-07-08

- itch.io publish automation.
- Ignore OS junk files (`.DS_Store`, `Thumbs.db`).

## [0.1.1] – 2026-07-04

- Fixed a Python 3.12 crash in frozen builds.

## [0.1.0] – 2026-07-04

Initial release. Tower defense with an economy rebalance, tank enemies (rotating muzzle,
turret-killing fire), HP bars, and PyInstaller packaging with per-OS release CI.
